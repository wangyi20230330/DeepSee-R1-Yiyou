"""Communications-only cumulative NDJSON in, public advice out. All exceptions fail closed."""
import argparse
import json
import sys
from pathlib import Path
from time import perf_counter

from signs85 import NAMES, STAR_STATUS
import buffs85
import hud110
from life119 import Lives
from journal import compare, finish, report, append, STATS
from rule_modes import allowed as rule_mode_allowed


class Gap(ValueError):
    """Only locally generated, field-level descriptions may reach the HUD."""


def actions(raw):
    result=[]
    for a in raw if isinstance(raw,list) else []:
        try: result.append(action(a))
        except (KeyError,TypeError,ValueError): continue
    return result


def safe_state(raw,notes,scope):
    state={}
    for side,name in zip(SIDES,('我方','对方')):
        p=raw.get(side) if isinstance(raw,dict) else None
        if not isinstance(p,dict):
            raise Gap('缺'+scope+name+'状态')
        for key,label in (('pet_id','出战编号'),('hp','体力')):
            if type(p.get(key)) is not int or p[key]<(key=='pet_id'):
                raise Gap('缺'+scope+name+label)
        out=state[side]={'pet_id':number(p['pet_id']),'hp':p['hp']}
        # 记录完整的可见图标集合。来源不明或剩余为零的同号图标也算存在。
        raw_buffs=p.get('buffs')
        if isinstance(raw_buffs,list) and all(isinstance(b,dict) and
                all(type(b.get(k)) is int and b[k]>=0 for k in
                    ('id','sp_type','source_type','source_id','num','extra')) and
                isinstance(b.get('data'),list) and all(type(v) is int for v in b['data'])
                for b in raw_buffs):
            out['visible_buff_ids']=[b['id'] for b in raw_buffs]
        if type(p.get('max_hp')) is int and 0<p['max_hp']<100000 and p['max_hp']>=p['hp']:
            out['max_hp']=p['max_hp']
        else:notes.append(name+'体力上限未知')
        for key in ('shield','const_shield'):
            if type(p.get(key)) is int and 0<=p[key]<100000:out[key]=p[key]
        res=p.get('damage_resist')
        if isinstance(res,list) and len(res)==3 and all(type(v) is int and 0<=v<=35 for v in res):
            out['damage_resist']=res
        else:notes.append(name+'伤害抗性未知')
        if side=='enemy' and isinstance(p.get('shown_pp'),list):
            out['shown_pp']=[dict(id=h['id'],pp=h['pp']) for h in p['shown_pp'] if isinstance(h,dict)
               and type(h.get('id')) is int and h['id']>0 and type(h.get('pp')) is int and 0<=h['pp']<=255]
        stages=p.get('stages')
        if isinstance(stages,dict):
            out['stages']={k:stages[k] for k in STATS if type(stages.get(k)) is int and -6<=stages[k]<=6}
        if len(out.get('stages',{}))<len(STATS):notes.append(name+'能力不全')
        for field,keys,label in [('statuses',('id','turns'),'异常'),('signs',('id','lv'),'印记'),
                                 ('skills',('id','pp'),'配招'),('bench_hp',('pet_id','hp','max_hp'),'后备体力')]:
            if side=='enemy' and field in ('skills','bench_hp'):continue
            if not isinstance(p.get(field),list):
                notes.append(name+label+'不全')
                continue
            valid=[]
            for item in p[field]:
                if not isinstance(item,dict) or any(type(item.get(k)) is not int or not 0<=item[k]<=2**31-1 for k in keys):
                    notes.append(name+label+'不全')
                    continue
                v={k:item[k] for k in keys}
                if field=='signs':
                    v['engine_mark']=item.get('engine_mark') is True
                    for k in ('turns','sp'):
                        if type(item.get(k)) is int and -(2**31)<=item[k]<2**31:v[k]=item[k]
                if field=='statuses' and (v['id']>=45 or not 0<v['turns']<10000):
                    notes.append(f"{name}异常 #{v['id']} 没有认出")
                    continue
                if field=='bench_hp' and not v['hp']<=v['max_hp']<100000:continue
                # 阵亡换下后真服把上限报成 0（452812556 第 32 回合），沿用原上限。
                if field=='bench_hp' and v['max_hp']==0:del v['max_hp']
                valid.append(v)
            if field=='skills' and len(valid)!=len(p[field]):
                notes.append('配招缺格，保留已知槽位')
                continue
            out[field]=valid[:5] if field=='skills' else valid
    return state


def round_drains(current,state,notes):
    # 2595 图标 289 给出剩余回合、吸取分母和翻倍血线。其他来源不推断。
    rest=dict(current)
    for side,label in zip(SIDES,('我方','对方')):
        raw=current[side].get('buffs')
        if not isinstance(raw,list) or not all(isinstance(b,dict) for b in raw):continue
        found=[b for b in raw if b.get('id')==289]
        if len(found)!=1:continue
        b=found[0]
        if (b.get('sp_type'),b.get('source_type'),b.get('source_id'))!=(1,1,1):continue
        data=b.get('data')
        if not (isinstance(data,list) and len(data)==3 and data[0]==b.get('num') and
                all(type(x) is int and 0<x<=1000 for x in data)):continue
        state[side]['round_drain']=data
        rest[side]=dict(current[side],buffs=[x for x in raw if x is not b])
        notes.append(f'{label}效果 #289 吸取体力剩{data[0]}回合')
    return rest


def title(rt,a):
    if not a:return '动作未知'
    kind=a['action_type']
    if kind=='skill':
        k=a['skill_id'];return rt.moves.get(k,f'技能 #{k}')
    if kind=='item':
        k=a['item_id'];return rt.items.get(k,f'药 #{k}')
    if kind=='switch':
        k=a['to_pet_id'];return '换 '+rt.names.get(k,f'#{k}')
    return '空过'


def describe(rt,state,acts):
    notes=[];unknown=[];unlearned=[]
    for side,name in zip(SIDES,('我方','对方')):
        p=state[side]
        for v in p.get('signs',[]):
            if v.get('engine_mark'):continue
            code=v['id']
            label=NAMES.get(code,'未知印记')
            extra=''
            if code not in NAMES:
                unknown.append((side,code))
                extra='，没有认出'
            elif not rt.binding(v,p['pet_id']):
                extra='，仅显示'
            elif code in (143,149) and v.get('sp',0)>0:
                extra=f"，{v['sp']} 点"
            elif code==94:
                status=STAR_STATUS.get(v['lv'])
                extra=f'，{status}转星赐' if status else '，状态值待核'
            notes.append(f"{name}印记 #{code} {label} ×{v['lv']}"+extra)
        for h in p.get('skills',[]):
            k=h['id']
            if k not in rt.learned:
                label=rt.moves.get(k,f'技能 #{k}')
                unlearned.append(label)
                notes.append(f'{label} #{k} 没学过')
    for a in acts:
        if 'item_id' in a and a['item_id'] not in rt.battle_items:
            notes.append(f"药 #{a['item_id']} {title(rt,a)} 只记录")
    return notes,unknown,unlearned


def differences(diff):
    result=[]
    for d in diff:
        if d['field']!='hp' or d['engine'] is None:continue
        name='我方' if d['side']=='player' else '对方'
        if d['engine']>0 and d['observed']==0:result.append(name+'提前倒下')
        if d['engine']==0 and d['observed']>0:result.append(name+'仍存活')
    return result


class Session:
    def __init__(self,rt,root):
        self.rt=rt
        self.root=root
        self.previous_title=getattr(self,'current_title',None)
        self.current_title=None
        self.bid=None
        self.debug=getattr(self,'debug',False)
        self.board=None
        self.receipts=0
        self.missed=None
        self.locked=None
        self.latest=None
        self.visible_hp={}
        self.buffer=[]
        self.points={}
        self.first_record=False
        self.history=[]
        self.pending=[]
        self.started=False
        self.closed=False
        self.replaying=False
        self.recent=[]
        self.changed=0

    def write(self,kind,turn,**kwargs):
        if self.replaying:return
        if self.first_record:
            kwargs['version']=self.rt.version
            self.first_record=False
        self.buffer.append(dict(kind=kind,turn=turn,**kwargs))

    def resume_curve(self):
        # Read once on joining a match, including a hot reload. Never infer missing odds.
        path=self.root/str(self.bid)/'advisor.jsonl'
        self.first_record=not path.exists() or not path.stat().st_size
        if self.first_record:return
        with path.open(encoding='utf-8') as f:
            for line in f:
                try:r=json.loads(line)
                except ValueError:continue
                if not isinstance(r,dict) or r.get('battle_id')!=self.bid or r.get('kind')!='advice':continue
                board=r.get('draft_board')
                if (isinstance(board,list) and len(board)==19 and board[0]==1
                    and all(type(x) is int and 0<=x<=2**31-1 for x in board)):
                    self.board=board
                if (r.get('phase') in ('fight','replace') and type(r.get('turn')) is int
                    and isinstance(r.get('win_prob'),(float,int)) and 0<=r['win_prob']<=1):
                    self.points[r['turn']]=r['win_prob']

    def curve(self,history):
        # The result of hand N is visible at decision N+1. A replacement
        # followed by another decision in the same round has one shared x.
        falls={r['turn']+1:[s for s in SIDES if r.get('state',{}).get(s,{}).get('hp')==0]
               for r in history}
        return [dict(turn=t,win_prob=p,down=falls.get(t,[])) for t,p in sorted(self.points.items())]

    def flush(self):
        if self.buffer:
            append(self.root,self.bid,self.buffer)
            self.buffer.clear()

    def stop(self,reason,t):
        if self.bid is not None:
            self.write('stop',t,reason=reason)
        return dict(type='stop',status=reason,curve=self.curve(self.history))

    def replace(self,swaps,t):
        for raw in swaps or []:
            side=raw['side']
            if side not in SIDES:continue
            v=dict(side=side,action_type='switch',to_pet_id=number(raw['to_pet_id']))
            if v in self.pending:continue
            if side in self.pre['replace'] and self.pre[side]['pet_id']!=v['to_pet_id']:
                self.pre=self.rt.play({side:dict(v,arrival=raw.get("arrival"))})
            self.pending.append(v)
            self.write('replacement',t,swap=v)

    def reserves(self,history,state):
        """对方可能换上的精灵和可能性：露过面的一定在队里，没露面的按剩余名额平摊。"""
        seen=dict.fromkeys(self.rt.known_foe,1.)
        seen.pop(state['enemy']['pet_id'],None)
        for rec in history:
            p=(rec.get('state') or {}).get('enemy') or {}
            if p.get('hp')==0:seen.pop(p.get('pet_id'),None)
        if self.board:
            unseen=[p for p in self.board[7:] if p and p not in self.board[4:7] and p not in self.rt.known_foe]
            left=6-len(self.rt.known_foe)
            if left>0:seen.update((p,min(1.,left/len(unseen))) for p in unseen)
        return {p:w for p,w in seen.items() if p in self.rt.index}

    def settle(self,rec):
        rt=self.rt
        t=rec['turn']
        notes=[]
        truth=safe_state(rec.get('state'),notes,'结算')
        self.replace(rec.get('replacements'),t)
        self.pending=[]
        acts={}
        for side in SIDES:
            found=actions([v for v in rec.get('actions',[]) if isinstance(v,dict) and v.get('side')==side])
            if len(found)==1:
                acts[side]=found[0]
                raw=next(v for v in rec['actions'] if isinstance(v,dict) and v.get('side')==side)
                if 'to_pet_id' in found[0] and 'arrival' in raw:found[0]['arrival']=raw['arrival']
                if 'skill_id' in found[0] and type(raw.get('original_skill_id')) is int:
                    found[0]['original_skill_id']=raw['original_skill_id']
        # 2407 入场受致死伤害后可能先报 0，只有 2505 确认本人实际出手才恢复。
        # effect_des 102 圣光祝福的保留值为 1，不能把这次行动当作又一次补位。
        revived={}
        for swap in rec.get('replacements',[]):
            side=swap.get('side')
            entry=swap.get('arrival') or {}
            if (side in self.pre['replace'] and 'skill_id' in acts.get(side,{})
                    and entry.get('pet_id')==self.pre[side]['pet_id']==3577
                    and entry.get('hp')==self.pre[side]['hp']==0):
                revived[side]=dict(pet_id=entry['pet_id'],hp=1)
        if revived:
            self.pre=rt.sync(revived,round_no=t-1)
            notes.append('补位后已实际出招，按圣光祝福保留 1 点体力')
        click=actions([rec.get('clicked')])
        clicked=click[0] if click else None
        causes=[]
        for side,who in zip(SIDES,('我方','对方')):
            causes.append(who+'魂印 '+str(self.pre[side]['soul']))
            a=acts.get(side,{})
            if 'skill_id' in a:
                h=a['skill_id']
                causes.append(f"{who}技能 {h} 词条 {rt.effects.get(h,'未知')}")
                if h not in rt.learned:notes.append(f"{who}{title(rt,a)} #{h} 没学过")
            elif 'item_id' in a:
                causes.append(f"{who}药剂 {a['item_id']}")
        extra,_,_=describe(rt,truth,list(acts.values())+click)
        notes.extend(extra)
        try:
            if len(acts)!=2:raise ValueError('双方动作不全')
            pred=rt.play(acts)
        except ValueError:
            # No fabricated prediction. Drop this simulation only and rebuild
            # the next decision point from the observed board.
            pred={s:{} for s in SIDES}
            notes.append('动作不全或模拟未能结算，按实况继续')
        for s in SIDES:
            if pred[s] and self.pre[s]['pet_id']!=pred[s]['pet_id']:
                who='我方' if s=='player' else '对方'
                causes.append(f"{who}入场魂印 {pred[s]['soul']}")
        self.lives.settle(rec,self.pre,truth,notes)
        self.missed=(t,hud110.miss(pred,truth))
        diff=compare(pred,truth,causes)
        notes.extend(differences(diff))
        self.recent=list(dict.fromkeys(notes))
        self.changed=len(diff)
        labels=' / '.join(title(rt,acts.get(s)) for s in SIDES)
        lost=any(p['hp']>0 and p['pet_id']==truth['player']['pet_id'] and truth['player']['hp']==0
                 for p in self.pre['player']['bench_hp'])
        observations=rt.match123.update(rec,self.pre) if rt.match123.use_damage else []
        self.write('settle',t,panel123=rt.match123.describe(truth),observations=observations,actions=acts,labels=labels,clicked=clicked,
                   clicked_label=title(rt,clicked) if clicked else None,notes=self.recent,
                   lost=lost,diff=diff,events=pred.get('events',[]),observed=truth,
                   predicted={s:{k:pred[s][k] for k in truth[s] if k in pred[s]} for s in SIDES})
        self.pre=rt.sync(truth,round_no=t if not pred['player'] else None)
        self.history.append(rec)

    def reset(self,b):
        self.history=[]
        self.pending=[]
        self.lives=Lives(b)
        self.pre=self.rt.open(b)
        self.started=True

    def entry_hp(self,live,history):
        # 2407 可能先报 0。只修正本帧副本，不把估值写回回执或下次的实测记录。
        current=dict(live['current'])
        guesses={}
        if history[:len(self.history)]!=self.history:
            self.visible_hp.clear()
        for rec in history[len(self.history):]:
            for side,p in rec.get('state',{}).items():
                if p.get('hp',0)>0:self.visible_hp[side,p['pet_id']]=p['hp']
        entering={(a['side'],a['to_pet_id']) for a in live.get('pending_switches') or []}
        if len(history)==len(self.history):
            entering.update((a['side'],a['to_pet_id']) for a in self.pending)
        for side,p in current.items():
            key=side,p['pet_id']
            if p['hp']>0:
                self.visible_hp[key]=p['hp']
                continue
            prior=history[-1]['state'].get(side,{}) if history else {}
            changed=prior.get('hp')==0 and prior.get('pet_id')!=p['pet_id']
            if live.get('trigger')!='switch' or 'statuses' in p or not (key in entering or changed):
                continue
            last=self.visible_hp.get(key)
            maximum=p.get('max_hp')
            if not maximum and self.started and self.pre[side]['pet_id']==p['pet_id']:
                maximum=self.pre[side]['max_hp']
            hp=min(last,maximum) if last and maximum else last or maximum
            if not hp:continue
            guesses[side]=f'先按上次的 {hp} 点算' if last else '先按满血算'
            current[side]=dict(p,hp=hp)
            if 'bench_hp' in p:
                current[side]['bench_hp']=[dict(v,hp=hp) if v.get('pet_id')==p['pet_id'] else v
                                           for v in p['bench_hp']]
        return dict(live,current=current),guesses

    def handle(self,msg):
        start=perf_counter()
        kind=msg.get('type')
        if kind=='waiting':
            self.locked=self.latest
            return dict(type='stop',status='等待对方选人' if msg.get('cmd')==45144 else '等待结算')
        if kind=='source_lost':
            self.locked=self.latest=None
            if self.bid and not self.closed and self.receipts:
                finish(self.root/str(self.bid))
            return self.stop('数据断了',len(self.history)+1)
        if kind=='bp_snapshot':
            b=msg['bp']; bid=number(b['session_id'])
        else:
            require(kind=='battle_snapshot','未知快照')
            b=msg['battle']; bid=number(b['battle_id'])
        if bid!=self.bid:
            self.__init__(self.rt,self.root)
            self.bid=bid
            self.resume_curve()
        rt=self.rt
        if kind=='bp_snapshot':
            require(not self.started and not self.closed,'选人已结束')
            if 'opponent_pool' not in b or 'my_bag' not in b:
                return dict(type='stop',status='正在读双方精灵')
            if msg.get('source')=='screen' or b.get('partial'):
                raise Gap('选人通信不完整')
            if b['phase']=='ban' and len(b.get('my_bans',[]))>=3:
                return dict(type='stop',status='等对手禁完')
            if b['phase']=='lineup' and len({b['my_starter'],*b.get('my_lineup',[])})>=6:
                return dict(type='stop',status='选好了，等开打')
            result,self.board,t=rt.bp(b)
            # Public draft IDs are also input to every subsequent fight decision.
            if self.board:result['draft_board']=self.board
            phase=b['phase']
        else:
            live=b['_live']
            history=b['turns']
            for rec in history[self.receipts:]:
                actual={a.get('side'):a for a in rec.get('actions',[])}
                labels=' / '.join('未出手' if actual.get(k,{}).get('not_executed') else title(rt,actual.get(k)) for k in SIDES)
                self.write('receipt',rec['turn'],labels=labels,observed={k:{'hp':p['hp']} for k,p in rec['state'].items() if 'hp' in p},
                           clicked_label=title(rt,rec['clicked']) if rec.get('clicked') else None,
                           replaced='、'.join(hud110.SIDES[a['side']]+' '+title(rt,a) for a in rec.get('replacements',[])))
                self.receipts+=1
            if 'current' in live:
                live,guesses=self.entry_hp(live,history)
                parsed=safe_state(live['current'],[],'当前')
                buffs85.read(round_drains(live['current'],parsed,[]),parsed,[])
                entries=hud110.inventory(rt,live['current'],parsed,history)
                self.write('scene',len(history)+1,entries=entries)
                self.latest=(len(history)+1,not parsed['player']['hp'])
                if self.locked!=self.latest:self.locked=None
            winner=b.get('result',{}).get('winner') if b.get('result') else None
            if winner:
                require(winner in (*SIDES,'draw'),'结算未知')
            if live.get('trigger') not in ('battle_start','battle_begin','turn_end','battle_end','switch','decision') or any(
                    'state_source' in rec for rec in history) or 'visible_actions' in live or msg.get('source')=='screen':
                raise Gap('只接收通信快照')
            if not rule_mode_allowed(b.get('rule_mode','sports')):
                if winner:return self.end(len(history),winner)
                return self.stop('非竞技对局',len(history)+1)
            notes=[]
            if not winner:
                state=safe_state(live.get('current'),notes,'当前')
                legal=actions(live.get('legal_actions'))
                if 'player' in guesses and all('to_pet_id' in a for a in legal):
                    # 录制器按 0 血只列换人。恢复公开的有 PP 招式，仍走下方控制和封招筛选。
                    legal.extend(dict(action_type='skill',skill_id=h['id'])
                                 for h in state['player'].get('skills',[]) if h['pp'] and h['id'])
                    legal.append(dict(action_type='pass'))
                if not legal:raise Gap('缺合法动作')
                if live.get('partial') or b.get('partial'):notes.append('通信快照不完整')
            require(not self.closed,'对局已结束')
            self.recent=[]
            self.changed=0
            self.current_title=b['players']['player'].get('title_id')
            changed=self.started and rt.equipment(b['players'])!=rt.gear
            conflict=history[:len(self.history)]!=self.history
            if not self.started or conflict or changed:
                old=0 if conflict else len(self.history)
                self.reset(b)
                if conflict:notes.append('历史已校正')
                self.write('start',1,own=rt.mine,lead=rt.known_foe[0],
                           gear=rt.gear[2],skills=rt.skill_ids,
                           baseline='我方物防按五维唯一解补全，无解或多解沿用原值。已露面对手按进场培养推算，缺字段按体力选模板。',panels=rt.panel_sources)
            else:old=len(self.history)
            rt.versions(b['players'])
            rt.match123.refresh(b)
            for rec in history[len(self.history):]:
                self.replaying=len(self.history)<old
                try:
                    self.settle(rec)
                except (ValueError,KeyError,TypeError,IndexError):
                    self.write('gap',len(self.history)+1,reason='历史结算不全，按下一个可见局面恢复')
                    self.history.append(rec)
                    self.pending=[]
                    notes.append('历史结算不全')
                finally:
                    self.replaying=False
            if winner:return self.end(len(history),winner)
            t=len(history)+1
            # 老录制器会把出招后的 2595 最后一段当作选招前的 switch。
            # 已提交时不让它覆盖护罩、异常和轮初受伤状态。2505 自带实际
            # replacements 和 2407 的 arrival，settle 会先补位、再放双方动作。
            if live.get('trigger')=='switch' and self.locked==self.latest and self.locked is not None:
                return self.stop('等待结算',t)
            switched=live.get('pending_switches') or [
                dict(side=s,to_pet_id=state[s]['pet_id']) for s in self.pre['replace']
                if state[s]['pet_id']!=self.pre[s]['pet_id']]
            self.replace(switched,t)
            # 早期校准流没有 waiting。对方补位的旧快照没有 2595 的阶段号，
            # 只认 2407 给出的体力和印记。不能拿不知先后的阶段值倒填轮初。
            current_source=live['current']
            if live.get('trigger')=='switch' and any(
                    z.get('side')=='enemy' for z in live.get('pending_switches',[])):
                skip={'shield','const_shield','stages','buffs','marks','statuses'}
                current_source={s:{k:v for k,v in p.items() if k not in skip}
                                for s,p in current_source.items()}
                state=safe_state(current_source,[],'补位')
            # 2407 先报入场体力，魂印 2291/2344 在独活登场时回满。
            # 只保留本次补位实际触发的回血，后续完整快照仍以真服为准。
            if live.get('trigger')=='switch' and history:
                for swap in self.pending:
                    side=swap['side']
                    pet=state[side]
                    entered=self.pre[side]
                    if not (swap['to_pet_id']==pet['pet_id']==entered['pet_id']==4706
                            and history[-1]['state'][side].get('hp')==0
                            and entered['soul'] in (2291,2344) and 'statuses' not in live['current'][side]
                            and 0<pet['hp']<pet.get('max_hp',0) and entered['hp']==entered['max_hp']):
                        continue
                    bench=pet.get('bench_hp',[])
                    if side=='player':
                        if len(bench)!=6 or any(q['hp'] for q in bench if q['pet_id']!=pet['pet_id']):
                            continue
                    else:
                        size=b['players'][side].get('team_size')
                        seen={p['pet_id']:p.get('hp') for r in history for p in (r['state'][side],)}
                        if not size or sum(h==0 for i,h in seen.items() if i!=pet['pet_id'])!=size-1:
                            continue
                    pet['hp']=pet['max_hp']
                    for q in bench:
                        if q['pet_id']==pet['pet_id']:q['hp']=pet['hp']
            live_diff=compare(self.pre,state,['选招前快照'])
            notes.extend(differences(live_diff))
            buff_notes=[]
            others=round_drains(current_source,state,buff_notes)
            # 62 只走印记同步。免控提示不依赖 2595 的效果列表是否齐全。
            for p in state.values():
                if p['hp'] and any(v['id']==62 and not v.get('engine_mark') and 0<v['lv']<=3
                                    for v in p.get('signs',[])):
                    p['immune']=True
            self.lives.publish(current_source,state)
            buffs85.read(others,state,buff_notes)
            left,legal=buffs85.rescue(history,legal)
            self.pre=rt.sync(state,live=True,round_no=len(history) if '历史结算不全' in notes else None)
            notes.extend(rt.soul_notes(self.pre))
            phase='replace' if not state['player']['hp'] or all('to_pet_id' in v for v in legal) else 'fight'
            current,_,_=describe(rt,state,legal)
            notes.extend(current)
            notes.extend(self.recent)
            # 自己刚补位时通信还没给能力等级和异常，按进场模拟的结果照常给建议，收全了再更新。
            # 库存更新只用于后续校正，提交后不重推。
            if self.locked==self.latest:
                return self.stop('等待结算',t)
            if live.get('round',t)!=t or live.get('trigger')=='battle_start':
                return self.stop('等待出招',t)
            # 对方倒下后要等我们出招才公开换谁，把可能换上的都算一遍，绝不干等。
            blind=self.pre['replace']==['enemy']
            seen=live['current']
            view=state
            if blind:
                # 倒下那只身上的护盾和限制随它下场，不能拿来拦我们的招。
                gone=dict(pet_id=state['enemy']['pet_id'],hp=0)
                seen={**seen,'enemy':gone}
                view={**state,'enemy':gone}
                entries=[v for v in entries if v['side']!='enemy']
            legal,excluded,blocks=hud110.filter_actions(rt,legal,seen,view)
            for v in excluded:v['action']=title(rt,v)
            if not legal:
                return self.stop(excluded[0]['reason'] if excluded else '没有可确认的动作',t)
            if blind:
                foes=self.reserves(history,state)
                if not foes:raise Gap('对方没有学过的后备了')
                result=rt.blind(state,dict(legal_actions=legal),self.board,foes)
                hint=f"他换谁还不知道，{result['simulated']} 种可能一起算"
            else:
                result=rt.decide(state,dict(legal_actions=legal),self.board)
            notes.extend(buff_notes)
            result.update(notice='',notes=list(dict.fromkeys(notes)),gear=rt.gear[2])
            if phase=='fight':hud110.shortlist(result,view,blocks,history)
            hud110.decorate(result,entries,seen,view,left,blocks,excluded)
            for candidate in result['top'][:3]:
                item=candidate.get('item_id')
                if item in left:candidate['remaining']=left[item]
            if blind:
                result['hints']=[hint,*result['hints']][:3]
                result['notice']=' · '.join(filter(None,(hint,result['notice'])))
            previous=self.missed[1] if self.missed and self.missed[0]==t-1 else ''
            if guesses:
                warning='。'.join(hud110.SIDES[side]+'刚上场那只血量还没报，'+text
                                  for side,text in guesses.items())
                result['hints']=[warning,*result['hints']][:3]
                result['notice']=' · '.join(filter(None,(warning,result['notice'])))
            hud110.star_warning(result,seen['enemy'])
            if 'item' in live.get('legal_unknown',[]):result['inventoryWarning']='药品库存未知'
            reasons=(hud110.risk(result,previous,seen),self.lives.warning(state))
            result['uncertain']='。'.join(dict.fromkeys(r for r in reasons if r))
            if not blind:rt.match123.hint(state,result)
            if live_diff:self.write('correction',t,diff=live_diff)
            if result['win_prob']<.01:
                warning='这局基本输了，拼一手'
                result['notice']=' · '.join(filter(None,(warning,result['notice'])))
                result['hints']=[warning,*result['hints']][:3]
        result.update(type='advice',phase=phase,turn=t,battle_id=bid)
        result['replay_ms']=round(elapsed(start)-result['model_ms'],3)
        self.write('advice',t,**{k:v for k,v in result.items() if k not in ('turn','battle_id','type')})
        if phase in ('fight','replace'):
            self.points[t]=result['win_prob']
            result['curve']=self.curve(history)
        result.pop('raw_policy',None)
        # 本回合交给窗口之后再持久化，仍在读下一帧之前完成。
        self.after_reply=True
        result['total_ms']=elapsed(start)
        return result

    def end(self,t,winner):
        self.write('end',t,winner=winner)
        self.flush()
        finish(self.root/str(self.bid))
        self.closed=True
        return dict(type='end',battle_id=self.bid,status={'player':'胜利','enemy':'落败','draw':'平局'}[winner],turn=t)

    def process(self,msg):
        self.after_reply=False
        try:
            return self.handle(msg)
        except Gap as e:
            result=self.stop(str(e),len(self.history)+1)
            b=msg.get('battle',{})
            win=(b.get('result') or {}).get('winner')
            if win in (*SIDES,'draw') and self.bid and not self.closed:
                return self.end(len(b['turns']),win)
            return result
        except Exception as e:
            self.started=False
            battle=msg.get('battle',{})
            final=(battle.get('result') or {}).get('winner')
            if final in (*SIDES,'draw') and self.bid==battle.get('battle_id') and not self.closed:
                self.write('gap',len(battle['turns']),reason='实况已收到，模拟结算不全')
                return self.end(len(battle['turns']),final)
            if isinstance(e,ValueError) and e.args and str(e.args[0]) in REASONS:
                reason=e.args[0]
            else:
                reason='局面不符，暂停建议'
            if self.debug:
                import traceback
                traceback.print_exc()
            return self.stop(reason,len(self.history)+1)
        finally:
            if not self.after_reply:self.flush()


REASONS=('缺己方六只','配招不全','没有可确认的动作','候选没学过','选人信息不全',
         '违反竞技限制','候选不全','首发或后排没学过','场上这只没学过，先自己打','非竞技对局','引擎与实况不符')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--logs',type=Path,default=Path(__file__).resolve().parents[1]/'logs')
    parser.add_argument('--replay',type=Path)
    parser.add_argument('--debug',action='store_true')
    parser.add_argument('--progress',action='store_true')
    parser.add_argument('--summary',action='store_true')
    args=parser.parse_args()
    if args.summary:
        print(report(sorted(p.parent for p in args.logs.glob('*/advisor.jsonl'))))
        sys.exit()
    def progress(stage):
        if args.progress:
            print(json.dumps(dict(type='loading',status=stage),ensure_ascii=False),flush=True)

    if args.progress:
        # The UI owns this private pipe. On early close, abort only this
        # loading process, even during a long library import or hash check.
        import os,select,threading
        loaded=threading.Event()
        def watch_owner():
            poll=select.poll()
            poll.register(sys.stdin.fileno(),select.POLLHUP|select.POLLERR)
            while not loaded.is_set():
                if poll.poll(100) and not loaded.is_set():os._exit(0)
        threading.Thread(target=watch_owner,daemon=True).start()
    progress('准备运行环境')
    from policy import Runtime, SIDES, require, number, elapsed, action
    session=Session(Runtime(progress=progress),args.logs)
    import sqlite3
    from paths import ENGINE
    with sqlite3.connect((ENGINE/'scripts/data/processed/seer_unity.sqlite').as_uri()+'?mode=ro',uri=True) as db:
        hud110.catalog(db)
    if args.progress:
        loaded.set()
        # Only the installer creates this one-use request. No game data in replies.
        folder=Path(__file__).resolve().parent
        try:
            token=(folder/'reload.request').read_text().strip()
            marker=folder.parent/'temp'/('hud122-'+token)
            if len(token)==32 and all(c in '0123456789abcdef' for c in token) and marker.is_dir():
                ready=marker/'ready.tmp'
                ready.write_text(json.dumps(dict(pid=os.getpid(),step=session.rt.version['step'],release=ENGINE.parent.name)))
                ready.replace(marker/'ready')
        except OSError:
            pass
    session.debug=args.debug
    print(json.dumps(dict(type='ready',version=session.rt.version)),flush=True)
    source=args.replay.open(encoding='utf-8') if args.replay else sys.stdin
    for line in source:
        try:
            obj=json.loads(line)
            if 'battle_id' in obj and 'turns' in obj:
                obj=dict(type='battle_snapshot',battle=obj)
            response=session.process(obj)
        except (ValueError,TypeError,AttributeError):
            response=session.stop('快照损坏',len(session.history)+1)
        # 外壳把「· 换人」标题当成和录制状态不符，会清掉补位建议。两种画法相同，发给外壳时统一按出招报。
        if response.get('phase')=='replace':response={**response,'phase':'fight'}
        try:
            print(json.dumps(response,ensure_ascii=False,separators=(',',':')),flush=True)
        finally:
            session.flush()
