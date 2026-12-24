
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import tempfile,time,unittest,os
from types import SimpleNamespace as NS
from pathlib import Path
from unittest.mock import Mock,patch
from 数据与分析.学习记录 import Learner,backups,replace_archive,roll_back,read
from 配置与维护.运行会话 import Session,atomic
from 数据与分析.运行报告 import report
from 战斗与巡逻.智能巡逻 import Planner,Memory
from 配置与维护.本地维护 import archive_preview,health,index_shot,shot_category
from 战斗与巡逻.弹药补给 import FreshScreen
from 战斗与巡逻.增益状态 import summary

class Patrol30(unittest.TestCase):
    def test_short_memory_rejects_duplicate_or_out_of_order(self):
        m=Memory(0)
        m.update(10,[1,3],40)
        m.update(10,[],40)
        m.update(9,[],40)
        m.update(11,[float('nan')],40)
        self.assertEqual((m.seen,m.count),(10,2))
        self.assertEqual(m.value(9),0)
    def test_navigation_cache_respects_blocks_and_generation(self):
        p=Planner(NS(platforms=[]),[],0)
        class Graph:
            risk={}
            cost_generation=0
            extra_seconds=lambda self,e:0
            def path(self,*args,**kwargs):
                return None if kwargs['blocked_edges'] else [NS(cost=1+self.cost_generation)]
        g=Graph()
        cost=lambda x=0,b=(),t=7:p.route_cost(g,('P',1),8,x,t,frozenset(b))
        self.assertEqual(cost(),1.3)
        self.assertIsNone(cost(b=['L1']))
        g.cost_generation=1
        self.assertEqual(cost(),2.3)
        for x in range(150):cost(x=x*128)
        self.assertEqual(len(p.costs),128)
    def test_replied_control_id_mismatch_does_not_replay_key(self):
        import threading,连接与构建.远程连接 as remote
        l=remote.RemoteLink.__new__(remote.RemoteLink)
        l.sock=Mock()
        l.lock=threading.Lock()
        l._alive=True
        l._id=0
        l.info={}
        with patch("连接与构建.远程连接.send_msg") as send,patch("连接与构建.远程连接.recv_msg",return_value=({"ok":True,"id":99},b"")):
            with self.assertRaisesRegex(remote.RemoteError,"操作结果未知"):
                l.call("key",op="press",key="a")
            send.assert_called_once()
        self.assertIsNone(l.sock)
    def test_edge_report_does_not_train_on_failure_or_stale_after(self):
        with tempfile.TemporaryDirectory() as td:
            cfg=NS(_app_dir=lambda:td,REMOTE_HOST='',MODE='platform',PATROL_STYLE='full',
                   SKILLS=[],SPEED_PCT=100,JUMP_PCT=100,SPEED_BONUS=0)
            s=Session(NS(md=NS(id=100)),cfg)
            s.valid=True
            e=NS(cost=2,x=41,kind='grab',frm=('P',1))
            after=NS(pid=1)
            s.edge(e,False,5,None,after,reason='未挂住目标绳')
            s.edge(e,False,7,None,after,reason='画面过期')
            self.assertFalse(s.learn.rows)
            s.edge(e,True,2,None,after)
            self.assertEqual((next(iter(s.edges.values()))['success_seconds'],s.count['未到达']),(2,1))
            text=report(s.data())
            self.assertIn('未挂住目标绳×1',text)
            self.assertIn('1/2  2.00s',text)
            e.kind='jump_across';after.x=141
            s.edge(e,True,1.5,(41,0),after,reason='受伤，可能被击退')
            self.assertNotIn('跳距/jump_across',s.learn.rows)
            s.edge(e,True,1.5,(41,0),after,reason='到达')
            self.assertEqual(s.learn.rows['跳距/jump_across']['x'],[100])

class Daily30(unittest.TestCase):
    def test_backup_rollback_never_applies_other_key(self):
        with tempfile.TemporaryDirectory() as td:
            a=Learner(td,['map','A'],None)
            b=Learner(td,['map','B'],None)
            a.add('滑行',12);a.save()
            b.add('滑行',9);b.save()
            replace_archive(a.path,a.key,dict(schema=1,key=a.key,rows={}))
            original=backups(a.path)[0]
            self.assertEqual(read(a.path)['rows'],{})
            self.assertRaises(ValueError,roll_back,b.path,b.key,original)
            roll_back(a.path,a.key,original)
            self.assertEqual(read(a.path)['rows']['滑行']['x'],[12])
            self.assertEqual(len(backups(a.path)),2)
            self.assertEqual(read(b.path)['rows']['滑行']['x'],[9])
    def test_corrupt_local_learning_ignores_bad_row(self):
        with tempfile.TemporaryDirectory() as td:
            a=Learner(td,['map','A'],None)
            atomic(a.path,dict(schema=1,key=a.key,rows={'滑行':{'n':'bad'},'移速':dict(n=1,x=[80],accepted=0,reverted=0)}))
            b=Learner(td,a.key,None)
            self.assertEqual(tuple(b.rows),('移速',))
    def test_archive_safe_preview_only_and_keep_newest(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            log=root/'日志';log.mkdir()
            now=time.time()
            for i in range(6):
                p=log/f'运行日志_20200101_12000{i}.log';p.write_bytes(bytes([i]))
                age=now-(90-i)*86400;os.utime(p,(age,age))
            p=log/'与此无关的手工记录.log';p.write_bytes(b'keep')
            count,size,rows=archive_preview(root,now=now)
            self.assertEqual((count,size,len(rows)),(3,3,3))
            self.assertEqual(len(list(log.iterdir())),7)
            self.assertNotIn(p.name,str(rows))
    def test_classified_shot_has_no_path_or_change(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            file=folder/'073045_卡住.jpg'
            file.write_bytes(b'unread')
            category=shot_category('血量异常')
            index_shot(folder,file,category)
            text=(folder/'分类索引.jsonl').read_text(encoding='utf8')
            self.assertIn('血蓝保护',text)
            self.assertNotIn(td,text)
            self.assertEqual(file.read_bytes(),b'unread')
    def test_health_no_console_or_game(self):
        d=health(Path(__file__).parent.parent)
        from 配置与维护.版本信息 import VERSION
        self.assertTrue(d.startswith(VERSION+' · '))
        self.assertIn('配置有效',d)
        self.assertIn('掉落数据库 · 只读完整性检查通过',d)
        self.assertIn('技能数据库 · 只读完整性检查通过',d)
    def test_fresh_supply_uses_single_purpose_observation(self):
        clock=Mock(return_value=10)
        f=FreshScreen()
        for invalid in (None,11,9.4):
            self.assertFalse(f.accept(invalid,clock))
        self.assertTrue(f.accept(9.9,clock))
        self.assertTrue(f.consume(clock))
        self.assertFalse(f.consume(clock))
        self.assertFalse(f.accept(9.9,clock))
        self.assertTrue(f.accept(10,clock))
        clock.return_value=10.51
        self.assertFalse(f.consume(clock))
    def test_buff_observed_status_is_not_assumed(self):
        b=NS(flower=object(),flower_seen=True,flower_got=None,_flower_observed_at=1,buff_last={'q':5})
        info=summary(b,[dict(key='q',name='火眼',every=30)],120,wall=10,mono=2)
        self.assertIn('图标已见，少于 60 秒',info)
        self.assertIn('25 秒后重按（非效果余时）',info)
        self.assertIn('暂无新画面确认',summary(b,[],120,wall=10,mono=4))
