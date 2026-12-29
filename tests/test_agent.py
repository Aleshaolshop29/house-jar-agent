import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import agent
class T(unittest.TestCase):
    def test_parse_idr(self):
        p=agent.parse_log("jual hijab 75000"); self.assertEqual(p["amount_idr"],75000); self.assertEqual(p["kind"],"income")
    def test_parse_usd_reward(self):
        p=agent.parse_log("reward 12 usd"); self.assertEqual(p["amount_idr"],192000); self.assertEqual(p["source"],"reward")
    def test_parse_rb_expense(self):
        p=agent.parse_log("bayar packaging 35rb"); self.assertEqual(p["amount_idr"],-35000); self.assertEqual(p["kind"],"expense")
    def test_parse_jt(self):
        self.assertEqual(agent.parse_log("komisi affiliate 1,5jt")["amount_idr"],1500000)
    def test_no_amount(self):
        with self.assertRaises(ValueError): agent.parse_log("hello")
    def test_summary_and_reply(self):
        c=agent.db(); s=agent.summary(c)
        self.assertEqual(s["goal_idr"],500_000_000); self.assertGreater(s["saved_idr"],0)
        self.assertIn("House Jar briefing",agent.agent_reply(c,"briefing"))
        self.assertIn("Recall",agent.agent_reply(c,"recall deposit"))
if __name__=="__main__": unittest.main()
