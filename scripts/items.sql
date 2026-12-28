-- engine-next-91 原物品定义。保留现有的训练药池。
INSERT INTO battle_items(item_id,name,item_type,hp,pp,remove_mon_stat,remove_all_mon_stat,remove_bt_lv_down,bonus,max_count,raw_json) VALUES
(300013,'高级体力药剂',NULL,100,NULL,NULL,NULL,NULL,NULL,9999,'{"ID": 300013, "Name": "高级体力药剂", "Max": 9999, "Desc": "恢复精灵100体力（不能在巅峰对决中使用）", "HP": 100}'),
(300017,'中级活力药剂',NULL,NULL,10,NULL,NULL,NULL,NULL,999,'{"ID": 300017, "Name": "中级活力药剂", "Max": 999, "Desc": "恢复精灵技能使用次数10次", "PP": 10}'),
(300157,'上等体力药剂',NULL,200,NULL,NULL,NULL,NULL,NULL,999,'{"ID": 300157, "Name": "上等体力药剂", "Max": 999, "Desc": "上等体力药剂:恢复精灵200体力，在任意对战中均可使用", "HP": 200}')
ON CONFLICT(item_id) DO NOTHING;

-- 2026-12-28 deepsee-jikun fork: public setup_data lacks the official
-- Battleitem_*.json snapshot, while builds.json's training/peak pool uses
-- these six item ids.  Values follow the engine's own comments
-- (seer-robot.h/seer-robot.cpp) and public Seer item descriptions:
--   300749 修的神奇药水     +170 HP, 解全部异常
--   300750 龙的振奋药水     +5 PP, 解除能力下降
--   300751 雷诺/雷锘的急救包 +330 HP
--   300656 王牌体力药剂     +250 HP
--   300861 至尊体力药剂     +300 HP
--   300018 高级活力药剂     +20 PP
INSERT INTO battle_items(item_id,name,item_type,hp,pp,remove_mon_stat,remove_all_mon_stat,remove_bt_lv_down,bonus,max_count,raw_json) VALUES
(300749,'修的神奇药水',NULL,170,NULL,NULL,1,0,NULL,5,'{"ID":300749,"Name":"修的神奇药水","HP":170,"RemoveAllMonStat":1,"Max":5}'),
(300750,'龙的振奋药水',NULL,NULL,5,NULL,0,1,NULL,5,'{"ID":300750,"Name":"龙的振奋药水","PP":5,"RemoveBtLvDown":1,"Max":5}'),
(300751,'雷诺的急救包',NULL,330,NULL,NULL,0,0,NULL,5,'{"ID":300751,"Name":"雷诺的急救包","HP":330,"Max":5}'),
(300656,'王牌体力药剂',NULL,250,NULL,NULL,0,0,NULL,999,'{"ID":300656,"Name":"王牌体力药剂","HP":250,"Max":999}'),
(300861,'至尊体力药剂',NULL,300,NULL,NULL,0,0,NULL,999,'{"ID":300861,"Name":"至尊体力药剂","HP":300,"Max":999}'),
(300018,'高级活力药剂',NULL,NULL,20,NULL,0,0,NULL,999,'{"ID":300018,"Name":"高级活力药剂","PP":20,"Max":999}')
ON CONFLICT(item_id) DO NOTHING;
