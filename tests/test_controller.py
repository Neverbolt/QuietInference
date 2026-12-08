import unittest
from quietinference.controller import Controller,Settings,Sample
from quietinference.hardware.telemetry import parse_metrics

class ControlTests(unittest.TestCase):
    def setUp(self):
        self.s=Settings()
        self.c=Controller(self.s,0)
        self.cap=20
        self.moves=[]
    def feed(self,start,end,rpm=1000,power=19,active=.9,temp=65):
        for t in range(start,end+1,2):
            v,why=self.c.step(t,self.cap,Sample(rpm,power,active,temp,temp))
            if v is not None:
                self.cap=v
                self.moves.append((t,v,why))
    def test_idle_no_windup_and_rewarm(self):
        self.feed(0,100)
        self.feed(102,300,power=.2,active=.01)
        self.assertEqual(self.moves,[])
        self.feed(302,420)
        self.assertEqual(self.moves,[])
        self.feed(422,422)
        self.assertEqual(self.cap,21)
    def test_slow_ramp(self):
        self.feed(0,210)
        self.assertEqual([(t,v) for t,v,_ in self.moves],[(120,21),(210,22)])
    def test_deadband(self):
        self.feed(0,400,rpm=2500)
        self.assertEqual(self.moves,[])
    def test_not_binding(self):
        self.feed(0,400,power=7)
        self.assertEqual(self.moves,[])
    def test_reduce_and_settle(self):
        self.feed(0,100,rpm=3400)
        self.assertEqual([(t,v) for t,v,_ in self.moves],[(46,18),(92,16)])
    def test_emergency_while_idle(self):
        self.feed(0,0,power=.1,active=0,temp=93)
        self.assertEqual(self.cap,8)
    def test_gap_resets_active(self):
        self.feed(0,100)
        self.feed(200,318)
        self.assertEqual(self.moves,[])
    def test_maximum(self):
        self.cap=40
        self.feed(0,400,power=39)
        self.assertEqual(self.moves,[])
    def test_minimum(self):
        self.cap=8
        self.feed(0,400,rpm=3400,power=8)
        self.assertEqual(self.moves,[])
    def test_validation(self):
        with self.assertRaises(ValueError):
            Settings(minimum=40,maximum=10).validate()
    def test_metrics(self):
        data={'fans':[{'name':'fan1','rpm':2100},{'name':'fan0','rpm':1900}], 'gpu_power':20,'gpu_active_ratio':.8,'temp':{'gpu_temp_avg':67,'cpu_temp_avg':60}}
        fans,s=parse_metrics(data)
        self.assertEqual(fans,[1900,2100])
        self.assertEqual(s.rpm,2100)
        data['temp']['gpu_temp_avg']=None
        with self.assertRaises(ValueError):
            parse_metrics(data)
if __name__=='__main__':
    unittest.main()
