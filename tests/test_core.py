import unittest
from core import Timeline, clean_lines, number

class TimelineTests(unittest.TestCase):
    def setUp(self):
        self.t=Timeline(); self.msg=dict(type='state',track='a',title='Demo',version=1,duration=10000,position=1000,playing=True,status='OK',lines=[{'start':2000,'text':'First'},{'start':4000,'text':'Second'},{'start':6000,'text':''}]); self.t.ingest(self.msg,10)
    def test_before_first(self): self.assertEqual(self.t.frame(now=10),('', '', 'First',0))
    def test_boundary(self): self.assertEqual(self.t.frame(now=11),('', 'First','Second',0))
    def test_progress(self): self.assertAlmostEqual(self.t.frame(now=12)[3],.5)
    def test_pause(self): self.t.ingest(dict(self.msg,playing=False,position=4500),10); self.assertEqual(self.t.current_position(11),4500)
    def test_seek_back(self): self.t.ingest(dict(self.msg,position=5000),10); self.t.ingest(dict(self.msg,position=2100),11); self.assertEqual(self.t.frame(now=11)[1],'First')
    def test_track_change(self): self.t.ingest(dict(type='state',track='b',version=2),11); self.assertEqual(self.t.lines,[]); self.assertTrue(self.t.needs_lines)
    def test_heartbeat(self): self.t.ingest({k:v for k,v in self.msg.items() if k!='lines'},11); self.assertEqual(len(self.t.lines),3); self.assertFalse(self.t.needs_lines)
    def test_instrumental(self): self.assertEqual(self.t.frame(now=15)[1],'')
    def test_offset(self): self.assertEqual(self.t.frame(offset=1000,now=10)[1],'First')
    def test_stale(self): self.assertFalse(self.t.fresh(13))
    def test_clamp(self): self.assertEqual(self.t.current_position(100),10000)
    def test_invalid(self): self.assertFalse(self.t.ingest([])); self.assertEqual(clean_lines([{},None,{'start':'NaN','text':'X'},{'start':1,'text':[]},{'start':True,'text':'Bool'}]),[])
    def test_sort(self): self.assertEqual(clean_lines([{'start':3,'text':'B'},{'start':1,'text':'A'}]),[(1,'A'),(3,'B')])

    def test_null_text_fields(self):
        self.t.ingest(dict(type='state', track=None, title=None, artist=None, status=None, version=2), 11)
        self.assertEqual((self.t.track, self.t.title, self.t.artist, self.t.status), ('', '', '', ''))
        self.assertFalse(self.t.needs_lines)

    def test_negative_and_bool_numbers_and_ends_hygiene(self):
        self.assertEqual(number(-5, -1), -1)
        self.assertEqual(number(-5, 0), 0)
        self.assertEqual(number(True, -1), -1)
        self.t.ingest(dict(
            type='state', track='a', version=2, duration=10000, position=0, playing=True,
            lines=[
                {'start': -5, 'end': 500, 'text': 'BadNegative'},
                {'start': 0, 'end': 1000, 'text': 'ZeroOld'},
                {'start': 0, 'end': 0, 'text': 'ZeroNew'},
                {'start': 2000, 'end': 3000, 'text': 'WithEnd'},
            ],
        ), 11)
        self.assertEqual(self.t.lines, [(0, 'ZeroNew'), (2000, 'WithEnd')])
        self.assertNotIn(0, self.t.ends)
        self.assertEqual(self.t.ends.get(2000), 3000)

    def test_version_mismatch_without_lines_flags_resync(self):
        self.t.ingest(dict(type='state', track='a', version=2, duration=10000, position=2500, playing=True), 11)
        self.assertTrue(self.t.needs_lines)
        self.assertEqual(len(self.t.lines), 3)
        self.t.ingest(dict(type='state', track='a', version=2, duration=10000, position=2600, playing=True, lines=[{'start': 2000, 'text': 'Updated'}]), 12)
        self.assertFalse(self.t.needs_lines)
        self.assertEqual(self.t.lines, [(2000, 'Updated')])

    def test_fresh_uninitialized_and_custom_ttl(self):
        empty = Timeline()
        self.assertFalse(empty.fresh(now=1.0))
        self.assertTrue(self.t.fresh(now=13.5, ttl=4.0))
        self.assertFalse(self.t.fresh(now=14.1, ttl=4.0))

    def test_sampled_at_compensation(self):
        self.t.ingest(dict(self.msg, position=1000, playing=True, sampledAt=100_000), now=11, wall_now=100.25)
        self.assertEqual(self.t.position, 1250)
        self.t.ingest(dict(self.msg, position=1000, playing=True, sampledAt=100_000), now=11, wall_now=101.0)
        self.assertEqual(self.t.position, 1000)
        self.t.ingest(dict(self.msg, position=1000, playing=False, sampledAt=100_000), now=11, wall_now=100.2)
        self.assertEqual(self.t.position, 1000)
        self.t.ingest(dict(self.msg, position=1000, playing=True, sampledAt=True), now=11, wall_now=100.2)
        self.assertEqual(self.t.position, 1000)

    def test_karaoke_sweep_caps_long_gap(self):
        t = Timeline()
        t.ingest(dict(
            type='state', track='a', version=1, duration=30000, position=0, playing=True,
            lines=[
                {'start': 1000, 'text': 'Short'},
                {'start': 11000, 'end': 13000, 'text': 'Explicit end'},
                {'start': 20000, 'text': 'End'},
            ],
        ), now=10)
        # 'Short' has len 5 -> est_dur = max(2500, 1200 + 550) = 2500ms (ends at 3500ms, not 11000ms)
        self.assertAlmostEqual(t.frame(now=13.5)[3], 1.0)
        # Explicit end at 13000ms is respected
        self.assertAlmostEqual(t.frame(now=22.0)[3], 0.5)
        self.assertAlmostEqual(t.frame(now=23.0)[3], 1.0)

if __name__=='__main__': unittest.main()
