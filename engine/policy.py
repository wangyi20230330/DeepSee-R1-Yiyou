"""Published training API, CPU-only. Nothing here drives the game."""
import ctypes as ct
import hashlib
import json
import os
import pickle
import re
import sqlite3
import sys
from pathlib import Path
from time import perf_counter

import numpy as np
import torch
from draft import Draft
from env import Arena, Pool, D, BOARD
from model import Policy, vocabulary
from paths import ENGINE
from version import check_version
from signs85 import RULES
import buffs85
import panel123
from rule_modes import allowed as rule_mode_allowed

SIDES = ('player', 'enemy')
IDS = {'skill':'skill_id','switch':'to_pet_id','item':'item_id','pass':None}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def number(x):
    require(type(x) is int and 0 < x <= 2**31-1, '编号缺失')
    return x


def action(a):
    kind = a['action_type']
    field = IDS[kind]
    return {'action_type':kind, **({field:number(a[field])} if field else {})}


def elapsed(start):
    return round((perf_counter()-start)*1000, 3)


# One x86_64 build of the engine, random source and all three plugin families.
BINARY_SHA256 = {'build/libarena.so': '828db0b6d8783f7dfe3d96b483c81b6aa89a0f57996f890f153493edba4ffcab', 'build/libsbs_rand.so': '2c81b84f1a837b8d022e97bb2a918929d276597bceb23baca1a307957c6e34d2', 'build/plugins/moves_lib/liblib_1.so': '6ef838d85c689c1162263be84391b417ef1911ed559001435e4834cd2f0b48e5', 'build/plugins/soul_lib/liblib_1.so': '032eaaacb55e2d2003c0eb4568c04bd23e12af36793dd812fe0f106da0667036', 'build/plugins/suit_lib/liblib_1.so': '139857dbe71c4f5a93d37eafa1932ef444e5074fb9be600b137872587d061537'}
def check_libraries(root):
    actual={p.relative_to(root).as_posix() for p in (root/'build').rglob('*.so*') if p.is_file()}
    require(actual==set(BINARY_SHA256), '引擎动态库清单不符 '+str(sorted(actual ^ set(BINARY_SHA256))))
    for name,expected in BINARY_SHA256.items():
        path=root/name
        require(path.resolve()==path and hashlib.sha256(path.read_bytes()).hexdigest()==expected,
                '引擎动态库版本混用，拒绝启动 '+name)

class Runtime:
    def __init__(self, refine=None, progress=None):
        torch.set_num_threads(2)
        self.refine = refine  # 73: (public observation, legal mask, policy probabilities) -> probabilities
        root = ENGINE.parent
        if progress:progress('核对引擎动态库')
        check_libraries(root)
        if progress:progress('核对存档')
        self.version = json.loads((root/'g4-45.json').read_text())
        file = root/self.version['file']
        with file.open('rb') as f:
            require(hashlib.file_digest(f, 'sha256').hexdigest() == self.version['sha256'], '权重损坏')
        if progress:progress('载入存档')
        checkpoint = torch.load(file, map_location='cpu', weights_only=True)
        check_version(checkpoint, file)
        require(checkpoint['step'] == self.version['step'], '发布步数不符')
        games = checkpoint['games']
        require(type(games) is int and games >= 0, '存档局数不符')
        self.version.update(games=games, release=root.name)
        self.version['engine'] = checkpoint['engine_sha256']
        if progress:progress('读取精灵和配招')
        ids = root/'see/ids.json'
        require(ids.is_file() and hashlib.sha256(ids.read_bytes()).hexdigest() == self.version.get('ids_sha256'),
                '发布目录的编号表与模型不匹配')
        require(json.loads(ids.read_text())['engine'] == checkpoint['engine_sha256'], '编号表与引擎不匹配')
        vocab=checkpoint['vocab']
        for key,table in (('pets','pets.weight'),('moves','moves.weight'),('sources','public.sources.weight')):
            require(len(vocab[key]) == len(set(vocab[key])) == checkpoint['model'][table].shape[0],
                    '编号表与模型形状不匹配 '+key)
        self.pool = pool = Pool()
        require(vocabulary(pool,vocab)==vocab, '编号表含模型未学习的行，请先迁移模型')
        self.learned=set(checkpoint['vocab']['moves'])
        if progress:progress('载入模型')
        self.net = Policy(checkpoint['shape'], vocab)
        self.net.expand(checkpoint['model'])
        self.net.eval()
        if progress:progress('载入对战规则')
        self.arena = arena = Arena(pool, 1, 1)
        lib = arena.lib
        lib.advisor.restype = ct.c_char_p
        lib.advisor.argtypes = [ct.c_void_p, ct.c_char_p, ct.c_void_p, ct.c_void_p]
        self.index = {int(v):i for i,v in enumerate(pool.ids)}
        with sqlite3.connect((ENGINE/'scripts/data/processed/seer_unity.sqlite').as_uri()+'?mode=ro',uri=True) as db:
            self.book123=panel123.load(db)
            self.moves = dict(db.execute('select id,name from moves'))
            self.trait_rows={}
            self.instant_ids=set()
            for idx,eid,args,name in db.execute('select idx,effect_id,args,desc from new_se where stat=1'):
                params=tuple(map(int,(args or '').split()))
                key=(eid,params+(0,)*(8-len(params)))
                self.trait_rows.setdefault(key,[]).append(idx)
                if name=='瞬杀':self.instant_ids.add(idx)
            self.battle_items={i for i, in db.execute('select item_id from battle_items')}
            self.wear_stats=list(db.execute('select item_id,stat_index,amount,add_way,target_monster from custom_equip_stats where pvp=1'))
            self.titles={}
            for i,name,memo,target in db.execute('select id,name,memo,target_monster from title_stats'):
                found=re.search(r'\bspe_name_bonus=(\d+)\b',memo or '')
                if found and int(found.group(1))>0:
                    self.titles.setdefault(int(found.group(1)),[]).append((i,name,target))
            self.items = dict(db.execute('select item_id,name from battle_items'))
            self.cloths = {k:(name,suit) for k,name,suit in db.execute('select item_id,name,suit_id from equip')}
            self.suits = {k:(name,set(json.loads(parts))) for k,name,parts in
                          db.execute('select id,name,cloths from suit where cloths is not null') if parts and parts.startswith('[')}
            self.names = dict(db.execute('select id,name from monsters'))
            self.buff_moves = buffs85.catalog(db)
            self.effects = dict(db.execute('select id,side_effect from moves'))
        self.levels = pool.rules.membership[pool.rules.labels][None]
        self.public = pool.rules.public(self.levels)

    def call(self, **request):
        a = self.arena
        out = a.lib.advisor(a.ptr, json.dumps(request).encode(), a.base.ctypes.data, a.mask.ctypes.data)
        if not out:
            raise ValueError('引擎与实况不符', a.lib.arena_error().decode())
        return json.loads(out)

    @torch.inference_mode()
    def score(self, x, legal, opts, bp=False):
        t = perf_counter()
        require(legal.any(), '没有可确认的动作')
        lp,v = self.net(torch.from_numpy(x), torch.from_numpy(legal), bp=bp)
        probs = lp.exp()[0].numpy()
        if self.refine and not bp:
            probs = self.refine(x.copy(), legal.copy(), probs.copy())
        require(np.isfinite(probs).all() and (probs>=0).all() and abs(probs.sum()-1)<.001
                and not probs[~legal[0]].any() and torch.isfinite(v).all(), '模型输出无效')
        top = [dict(opts[i], confidence=float(probs[i])) for i in (-probs).argsort()
               if legal[0,i]]
        return dict(top=top[:3], **({} if bp else dict(raw_policy=top)), win_prob=(1+v.item())/2, model_ms=elapsed(t),
                    legal=[opts[i] for i in np.flatnonzero(legal[0])])

    def bp(self, data):
        require(rule_mode_allowed(data.get('rule_mode','sports')) and not data.get('partial'), '选人信息不全')
        full = [data['my_bag'], data['opponent_pool']]
        # 没学过的精灵不参与计算，其余照常给建议。
        bags = [[p for p in bag if number(p['pet_id']) in self.index] for bag in full]
        skipped = [self.names.get(p['pet_id'],str(p['pet_id'])) for bag in full for p in bag if p['pet_id'] not in self.index]
        idx = np.zeros((1,2,12),np.int32)
        pos = []
        for s,bag in enumerate(bags):
            ids = [number(p['pet_id']) for p in bag]
            require(6<=len(ids)<=12 and len(set(ids))==len(ids), '候选不全')
            idx[0,s,:len(bag)] = [self.index[p] for p in ids]
            rules = self.pool.rules
            counts = np.bincount(rules.labels[idx[0,s,:len(bag)]], minlength=len(rules.cap))
            require((counts<=rules.cap).all(), '违反竞技限制')
            pos.append({number(p['catch_time']):i for i,p in enumerate(bag)})
            require(len({p['catch_time'] for p in full[s]})==len(full[s]),'候选号重复')
        draft = Draft(self.pool,idx,self.levels)
        phase = data['phase']
        bans = [data.get('opp_bans',[]),data.get('my_bans',[])]
        for s in range(2):
            require(len(set(bans[s]))==len(bans[s])<=3, '禁选重复')
            for k in bans[s]:
                if k in pos[s]:draft.banned[0,s,pos[s][k]]=True
        if phase=='ban':
            draft.turn=len(bans[1])
            require(draft.turn<3,'等待首发')
        else:
            require(all(len(b)==3 for b in bans),'缺禁用名单')
            draft.turn=3
            if phase=='lineup':
                chosen=[data['my_starter']]+[k for k in data.get('my_lineup',[]) if k!=data['my_starter']]
                require(len(set(chosen))==len(chosen)<6, '后排已满或重复')
                for n,k in enumerate(chosen,1):
                    require(k in pos[0],'首发或后排没学过')
                    j=pos[0][k]
                    require(not draft.banned[0,0,j],'首发或后排被禁')
                    draft.chosen[0,0,j]=n
                if data.get('opp_starter') in pos[1]:
                    draft.chosen[0,1,pos[1][data['opp_starter']]]=1
                draft.turn+=len(chosen)
            else:
                require(phase=='starter','未知选人阶段')
        x,legal = draft.view()
        target = int(phase=='ban')
        legal[0,0,len(bags[target]):]=False
        for row,s in enumerate((target,1-target)):
            x[0,0,16+row*72+6*len(bags[s]):16+(row+1)*72]=0
        prefix={'ban':'禁','starter':'首发','lineup':'选'}[phase]
        opts=[dict(action_type=phase,pet_id=p['pet_id'],catch_time=p['catch_time'],
                   label=prefix+' '+self.names[p['pet_id']]) for p in bags[target]]
        board=None
        if all(len(b)==3 for b in bans):
            board=[1]+[bags[s][pos[s][k]]['pet_id'] if k in pos[s] else 0 for s in range(2) for k in bans[s]]
            board += [p['pet_id'] for p in bags[1]]+[0]*(12-len(bags[1]))
        result=self.score(x[:,0],legal[:,0],opts,True)
        # Preserve every published slot, including candidates without an embedding.
        result['grid']=[dict(pet_id=p['pet_id'],label=self.names.get(p['pet_id'],str(p['pet_id'])),
                             slot=p['slot'],catch_time=p['catch_time'],banned=p['catch_time'] in bans[target])
                        for p in full[target]]
        if skipped:result['notice']='没学过 '+'、'.join(skipped)+'，没算进去'
        if phase!='ban':
            order=list(np.argsort(draft.chosen[0,0]))
            current=[opts[i] for i in order if draft.chosen[0,0,i]]
            step=draft.turn
            best=result['top'][0]
            while len(current)<6:
                current.append(best)
                draft.chosen[0,0,pos[0][best['catch_time']]]=len(current)
                draft.turn+=1
                if len(current)==6:
                    break
                a,m=draft.view()
                m[0,0,len(bags[0]):]=False
                if not m[0,0].any():
                    break
                for s in range(2):
                    a[0,0,16+s*72+6*len(bags[s]):16+(s+1)*72]=0
                proposal=self.score(a[:,0],m[:,0],opts,True)
                result['model_ms']+=proposal['model_ms']
                best=proposal['top'][0]
            result['selection']=current
            draft.turn=step
        return result,board,draft.turn+1

    def entry(self, pid, skills=None):
        require(pid in self.index,'场上这只没学过，先自己打')
        pool=self.pool
        choices=pool.choices[self.index[pid]]
        # Cultivation is a prior only. Install all observed slots before FSM start.
        def rank(pair):
            base,weight=pair
            return len(set(pool.entries[base]['skills']).intersection(skills or [])),weight
        return max(choices,key=rank)[0]+pool.tiers.index('280')

    def equipment(self, players, warnings=None):
        cfg=self.pool.cfg
        allowed=[s['id'] for s in cfg['suits']]
        gear=[];glasses=[];notes=[]
        for side,label in zip(SIDES,('我方','对方')):
            data=players[side]
            if 'cloth_ids' in data:
                worn={k for k in data['cloth_ids'] if type(k) is int and 0<k<=2**31-1}
                matches={sid for k in worn if k in self.cloths for sid in (self.cloths[k][1],)
                         if sid in self.suits and self.suits[sid][1] and self.suits[sid][1]<=worn
                         and all(self.cloths.get(piece,(None,None))[1]==sid for piece in self.suits[sid][1])}
                eyes={k for k in worn if k in self.cloths and str(k) in cfg['goggles']}
                suit=next(iter(matches)) if len(matches)==1 else None
                eye=next(iter(eyes)) if len(eyes)==1 else None
            else:
                suit=(data.get('suit') or {}).get('id')
                eye=data.get('goggles')
            gear.append(allowed.index(suit) if suit in allowed else -1)
            glasses.append(eye if str(eye) in cfg['goggles'] else 0)
            name=self.suits[suit][0] if suit in self.suits else '没有认出'
            if suit in self.suits and suit not in allowed:
                if warnings is not None and side=='player':
                    warnings.append('套装 AI 没学过：'+name.removesuffix('套装'))
                name+='（未建模）'
            lens=self.cloths[eye][0] if glasses[-1] else '没有认出'
            choices=self.titles.get(data.get('title_id'),[])
            title=choices[0][1] if len(choices)==1 else '未知'
            notes.append(f'{label}套装 {name}，目镜 {lens}，称号 {title}')
        return gear,glasses,notes

    def versions(self,players):
        self.soul_ids={}
        self.foe_ev={}
        for p in players['player']['pets']:
            ids={e.get('effect_id') for e in (p.get('effects') or []) if isinstance(e,dict)
                 and e.get('status')==5 and type(e.get('effect_id')) is int and 0<e['effect_id']<=65535}
            self.soul_ids[0,p['pet_id']]=next(iter(ids)) if len(ids)==1 else 0
        for p in players['enemy']['pets']:
            ev=p.get('ev')
            if isinstance(ev,list) and len(ev)==6 and all(type(v) is int and 0<=v<=255 for v in ev) and sum(ev)<=510:
                self.foe_ev[p['pet_id']]=list(ev)
            code=p.get('soul_id')
            self.soul_ids[1,p['pet_id']]=code if type(code) is int and 0<code<=65535 else 0

    def soul_notes(self,info):
        for s,pid,used,default,supported in info.get('souls',[]):
            if (s,pid) not in self.soul_ids:
                if s==1 and pid==info['enemy']['pet_id']:
                    yield f'对方当前 #{pid} 未提供2503魂印，使用默认 {used}'+('，引擎未实现' if not supported else '')
                continue
            source=f'2503，原默认 {default}' if self.soul_ids[s,pid] else '2503 未给，使用默认'
            if not supported:source+='，引擎未实现'
            if pid==4503 and pid not in self.index:source+='，模型未收录，按满级种族值'+('和实报学习力估算' if pid in self.foe_ev else '估算')
            yield f"{'对方' if s else '我方'} #{pid} 魂印 {used}（{source}）"

    def enemy_entry(self,pid):
        if pid==4503 and pid not in self.index:return -pid
        return self.entry(pid)

    def sync(self,state,live=False,round_no=None):
        request={}
        for side,p in state.items():
            q=request[side]=dict(p)
            pid=p['pet_id']
            q['align']=dict(action_type='switch',to_pet_id=pid,arrival=p)
            if side=='enemy':
                self.match123.attach(q,pid)
                self.match123.attach(q['align'],pid)
                q['align']['entry']=self.enemy_entry(pid)
                q['align']['soul_id']=self.soul_ids.get((1,pid),0)
                if pid in self.foe_ev:q['align']['ev']=self.foe_ev[pid]
                if pid not in self.known_foe:self.known_foe.append(pid)
            if 'signs' in p:
                q['signs']=[v for v in p['signs'] if v.get('engine_mark') or self.binding(v,pid)]
                # 公开 #114 才能推断未露面的支援。首个未截顶的实测值
                # 出现前只用公开培养分布；满血的队友只能给出下界。
                if side=='enemy' and 4732 not in self.known_foe:
                    count=next((v['lv'] for v in q['signs']
                                if v['id']==114 and not v.get('engine_mark')),0)
                    if 0<count<=7:
                        if self.feather_hp is None and self.book123 and 4732 in self.index:
                            rows=list(self.book123.templates(self,4732,side,self.match123.players))
                            if rows:self.feather_hp=panel123.Posterior(rows,'神羽').best[0]
                        hp,cap=p.get('hp'),p.get('max_hp')
                        if (not live and count+1==self.feather_count and
                                type(hp) is int and type(cap) is int and 0<hp<=cap):
                            self.feather_hp=hp if hp<cap or not self.feather_hp else max(hp,self.feather_hp)
                        if self.feather_hp:q['feather_hp']=self.feather_hp
                    self.feather_count=count
        if round_no is not None:request['round']=round_no
        return self.call(state=request,live=live)

    @staticmethod
    def binding(v,pid):
        r=RULES.get(v['id'])
        return r and (r['owner'] in (0,pid) or v['id']==100 and pid==4354 or v['id']==119 and pid==4946) and (v['id']!=101 or v['lv']<=3)

    def open(self,b):
        begin=next(e for e in b['events'] if e['type']=='battle_begin')
        players=b['players']
        self.versions(players)
        own=players['player']['pets']
        lead=number(begin['player_pet'])
        require(len(own)==6 and len({p['pet_id'] for p in own})==6,'缺己方六只')
        own=sorted(own,key=lambda p:p['pet_id']!=lead)
        require(own[0]['pet_id']==lead,'首发不符')
        self.mine=[number(p['pet_id']) for p in own]
        self.known_foe=[number(begin['enemy_pet'])]
        self.feather_count=None
        self.feather_hp=None
        self.skill_ids=[]
        for p in own:
            ids=[number(h['id']) for h in p.get('skills',[])]
            require(len(ids)<=5,'缺己方配招')
            self.skill_ids.append(ids)
        self.tiers=[self.levels[0,self.index[p]] for p in self.mine]
        cfg=self.pool.cfg
        self.wear_warnings=[]
        self.gear=self.equipment(players,self.wear_warnings)
        gear,glasses,_=self.gear
        stock=[cfg['medicines'][str(k)] for k in self.pool.items]
        panels=[]
        self.panel_sources={}
        self.match123=panel123.Match(self,b)
        worn=set(cfg['suits'][gear[0]]['parts']) if gear[0]>=0 else set()
        if glasses[0]:worn.add(glasses[0])
        for p in own:
            raw=p.get('stats')
            # 2503 顺序是攻、防、特攻、特防、速。已含称号，数值不再叠加模板。
            measured=(isinstance(raw,list) and len(raw)==5 and all(type(v) is int and 0<v<10000 for v in raw)
                      and type(p.get('max_hp')) is int and 0<p['max_hp']<100000)
            panel=None
            if measured:
                # 2503 已含套装和目镜。suit.cpp 在开战时会先加固定值、再乘百分比。
                # 只扣引擎实际装备的静态加成，保留其回合效果，不能再加一次晨曦的 60 速。
                panel=[raw[i] for i in (0,2,1,3,4)]+[p['max_hp']]
                source=self.match123.own_defense(p,panel)
                flat=[0]*6
                pct=[0]*6
                for item,i,value,way,target in self.wear_stats:
                    if item in worn and target in (0,p['pet_id']):
                        (pct if way else flat)[i]+=value
                panel=[(v*100+99+pct[i])//(100+pct[i])-flat[i] for i,v in enumerate(panel)]
                if min(panel)<=0:
                    panel=None
                    measured=False
            panels.append(panel)
            self.panel_sources[p['pet_id']]=source if measured else '280档估计'
        titles=[]
        for side in SIDES:
            choices=self.titles.get(players[side].get('title_id'),[])
            titles.append([choices[0][0],choices[0][2]] if len(choices)==1 else None)
        options=dict(panels=panels,titles=titles,own=[self.entry(p,ids) for p,ids in zip(self.mine,self.skill_ids)],
                     foe=self.enemy_entry(self.known_foe[0]),souls=[self.soul_ids[0,p] for p in self.mine],
                     lead_soul=self.soul_ids.get((1,self.known_foe[0]),0),size=players['enemy'].get('team_size',0),
                     skills=self.skill_ids,bindings=[{k:v for k,v in r.items() if k!='basis'} for r in RULES.values()],
                     suit=gear,glasses=glasses,stock=[stock,stock],seed=b['battle_id']%(2**32))
        # 公开印记仅校正场上效果，未露面的敌方精灵不进入名单或模型。
        if self.known_foe[0] in self.foe_ev:options['lead_ev']=self.foe_ev[self.known_foe[0]]

        self.match123.attach(options,self.known_foe[0],lead=True)
        # 只校正瞬杀归属。己方 2503 的 Stat=1 给出 Eid 和八个参数，
        # 缺记录、重复记录或匹配多档时均不猜星级。不读取对方未公开特性。
        def instant_override(p,index):
            rows=[e for e in (p.get('effects') or []) if isinstance(e,dict) and e.get('status')==1]
            if len(rows)!=1:return None
            args=rows[0].get('args')
            eid=rows[0].get('effect_id')
            if type(eid) is not int or not isinstance(args,list) or len(args)!=8:return None
            if not all(type(v) is int for v in args):return None
            ids=self.trait_rows.get((eid,tuple(args)),())
            if len(ids)!=1:return None
            prior=self.pool.entries[index].get('traitId')
            if prior in self.instant_ids or ids[0] in self.instant_ids:return ids[0]
        options['own_traits']=[instant_override(p,i) for p,i in zip(own,options['own'])]
        self.call(start=options)
        opening={'player':own[0]}
        other=next((p for p in players['enemy']['pets'] if p['pet_id']==self.known_foe[0]),None)
        if other:
            opening['enemy']={k:other[k] for k in ('pet_id','hp','max_hp') if k in other}
        self.call(state={'player':{'pet_id':lead,'bench_hp':own}})
        return self.call(state=opening)

    def play(self, actions):
        actual={s:action(a) for s,a in actions.items()}
        for side,a in actual.items():
            raw=actions[side]
            arrival=raw.get('arrival')
            if 'to_pet_id' in a and isinstance(arrival,dict) and arrival.get('pet_id')==a['to_pet_id']:
                hp,mx=arrival.get('hp'),arrival.get('max_hp')
                if type(hp) is int and type(mx) is int and 0<hp<=mx<100000:
                    known=a['arrival']=dict(hp=hp,max_hp=mx)
                    res=arrival.get('damage_resist')
                    if isinstance(res,list) and len(res)==3 and all(type(v) is int and 0<=v<=35 for v in res):
                        known['damage_resist']=res
                    if a['to_pet_id']==3788 and type(arrival.get('xin_hp')) is int and type(arrival.get('xin_max')) is int and 0<=arrival['xin_hp']<=arrival['xin_max']<100000:
                        known['xin_hp']=arrival['xin_hp']
            if a.get('skill_id')==13749 and raw.get('original_skill_id') in self.moves:
                a['skill_id']=raw['original_skill_id']
            if ('item_id' in a and a['item_id'] not in self.pool.items or
                    'skill_id' in a and a['skill_id'] not in self.moves):
                a['unmodelled']=True
        enemy=actual.get('enemy',{})
        if enemy.get('action_type')=='switch':
            pid=enemy['to_pet_id']
            self.match123.attach(enemy,pid)
            enemy['entry']=self.enemy_entry(pid)
            enemy['soul_id']=self.soul_ids.get((1,pid),0)
            if pid in self.foe_ev:enemy['ev']=self.foe_ev[pid]
            if pid not in self.known_foe:
                self.known_foe.append(pid)
        return self.call(play=actual)

    def frame(self,state,live,board):
        current=self.call(view=True,visible_buffs=[state[s].get("buffs",{}) for s in SIDES])
        a=self.arena
        x=a.x
        x[:,:D]=a.base
        x[:,D:]=self.public
        if board:
            x[:,BOARD:BOARD+19]=board
        level=np.asarray(self.tiers)
        x[:,174:992:144]=level/12
        x[:,175:992:144]=level<0
        foe=state['enemy']
        if 'hp_ratio' in foe and 'hp' not in foe:
            ratio=foe['hp_ratio']
            require(0<=ratio<=1,'血条无效')
            x[0,12]=ratio
            for k in range(1088,1376,48):
                if x[0,k+3]:
                    x[0,k+4]=ratio
        opts=[dict(action_type='skill',skill_id=h['id'],label=self.moves.get(h['id'],f"技能 #{h['id']}"))
              for h in current['player']['skills']]
        if len({o['skill_id'] for o in opts})<len(opts):  # 入魅后五格同名，靠剩余次数区分
            for o,h in zip(opts,current['player']['skills']):o['label']+=f"（剩 {h['pp']} 次）"
        opts.extend(dict(action_type='switch',to_pet_id=p,label='换 '+self.names[p]) for p in self.mine)
        opts.extend(dict(action_type='item',item_id=i,label=self.items[i]) for i in self.pool.items)
        opts.append(dict(action_type='pass',label='空过'))
        # Feed legality overrides simulated cooldown, PP and switch restrictions.
        # Keep only model actions with a concrete counterpart on the live board.
        provided=[action(v) for v in live['legal_actions']]
        dead=state['player']['hp']==0
        legal=np.array([[v.get('skill_id',1)>0 and action(v) in provided
                         and ('skill_id' not in v or v['skill_id'] in self.learned and v['skill_id'] in self.moves)
                         and (not dead or v['action_type']=='switch')
                         and v.get('to_pet_id')!=state['player']['pet_id']
                         for v in opts]],dtype=bool)
        return x,buffs85.guard(state,opts,legal,self.buff_moves),opts

    def decide(self,state,live,board):
        return self.score(*self.frame(state,live,board))

    @torch.inference_mode()
    def blind(self,state,live,board,foes):
        """对方倒下后换谁要等我们出招才公开。把每只可能换上的各模拟一遍，按可能性合成一份建议。

        foes：{精灵号: 可能性}。每只在分出来的子进程里走，本进程的对局不动。
        """
        t=perf_counter()
        frames=[]
        def start_child(pid,weight):
            r,w=os.pipe()
            child=os.fork()
            if not child:
                try:
                    os.close(r)
                    seen=self.play({'enemy':dict(action_type='switch',to_pet_id=pid)})
                    foe=dict(pet_id=seen['enemy']['pet_id'],hp=seen['enemy']['hp'],incoming=True)
                    out=self.frame({**state,'enemy':foe},live,board)
                except Exception as e:
                    out=str(e.args[:2])
                with os.fdopen(w,'wb') as f:
                    pickle.dump(out,f)
                os._exit(0)
            os.close(w)
            return child,r,pid,weight
        def collect(job):
            child,r,pid,weight=job
            try:
                with os.fdopen(r,'rb') as f:raw=f.read()
            finally:os.waitpid(child,0)
            out=pickle.loads(raw) if raw else '子进程没有结果'
            if isinstance(out,str):
                print('BLIND',pid,out,file=sys.stderr,flush=True)
            else:
                frames.append((weight,*out))
        jobs=[]
        try:
            for pid,weight in foes.items():
                jobs.append(start_child(pid,weight))
                if len(jobs)==2:collect(jobs.pop(0))
        finally:
            for job in jobs:collect(job)
        require(frames,'对方换谁都没能模拟')
        weight=np.array([f[0] for f in frames],float)
        weight/=weight.sum()
        legal=frames[0][2]
        opts=frames[0][3]
        require(legal.any() and all((f[2]==legal).all() for f in frames),'没有可确认的动作')
        lp,v=self.net(torch.from_numpy(np.concatenate([f[1] for f in frames])),
                      torch.from_numpy(np.concatenate([f[2] for f in frames])),bp=False)
        probs=weight@lp.exp().numpy()
        require(np.isfinite(probs).all() and abs(probs.sum()-1)<.001,'模型输出无效')
        top=[dict(opts[i],confidence=float(probs[i])) for i in (-probs).argsort() if legal[0,i]]
        return dict(top=top[:3],raw_policy=top,win_prob=float(1+weight@v.numpy().reshape(-1))/2,model_ms=elapsed(t),
                    legal=[opts[i] for i in np.flatnonzero(legal[0])],simulated=len(frames))
