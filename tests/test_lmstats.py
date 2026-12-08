import json, unittest
from quietinference.inference.lmstudio import parse

class LMStatsTests(unittest.TestCase):
    def test_completed(self):
        d={'timestamp':123,'data':{'type':'llm.prediction.output','modelIdentifier':'test-mlx','output':'secret','stats':{'tokensPerSecond':30.5,'promptTokensCount':600,'predictedTokensCount':90,'timeToFirstTokenSec':3,'totalTimeSec':6}}}
        m,p=parse(json.dumps(d),'model',100,20)
        self.assertEqual((m.kind,m.rate,m.tokens,m.output_tokens,m.ttft),('reported',30.5,600,90,3))
        self.assertEqual((p.kind,p.rate),('effective_prefill',200))
        self.assertNotIn('secret',repr(m))
        self.assertEqual(m.mono,20)
    def test_runtime_prefill(self):
        d={'data':{'type':'runtime.log','modelIdentifier':'test-gguf','message':'2.41.578.309 I slot print_timing: id 0 | task 211 | prompt eval time = 29699.81 ms / 14087 tokens ( 2.11 ms per token, 474.31 tokens per second)'}}
        m,=parse(json.dumps(d),'runtime')
        self.assertEqual((m.kind,m.rate,m.tokens,m.task),('prefill',474.31,14087,'211'))
    def test_runtime_decode(self):
        d={'data':{'type':'runtime.log','message':'llama_perf_context_print: eval time = 69676.65 ms / 4573 runs ( 15.24 ms per token, 65.63 tokens per second)'}}
        m,=parse(json.dumps(d),'runtime')
        self.assertEqual((m.kind,m.rate),('decode',65.63))
    def test_server_fallback(self):
        d={'data':{'type':'server.log','content':'[DEBUG] slot print_timing: id 0 | task 1 | prompt eval time = 100 ms / 100 tokens (1 ms per token, 1000 tokens per second)'}}
        self.assertEqual(parse(json.dumps(d),'server')[0].rate,1000)
    def test_missing_stats(self):
        self.assertEqual(parse('{"data":{"type":"llm.prediction.output","output":"hello"}}','model'),[])
    def test_bad_values(self):
        d={'data':{'type':'llm.prediction.output','stats':{'tokensPerSecond':True,'promptTokensCount':100,'timeToFirstTokenSec':0}}}
        m,=parse(json.dumps(d),'model')
        self.assertIsNone(m.rate)
    def test_no_prompt_content(self):
        self.assertEqual(parse('{"data":{"type":"llm.prediction.input","input":"secret"}}','model'),[])
    def test_bad_lines(self):
        for line in ['','not json','[]','{"data":null}']:
            self.assertEqual(parse(line,'model'),[])
    def test_zero_runtime(self):
        d={'data':{'type':'runtime.log','message':'llama_perf_context_print: prompt eval time = 0 ms / 0 tokens (0 ms per token, 0 tokens per second)'}}
        self.assertEqual(parse(json.dumps(d),'runtime'),[])
if __name__=='__main__':
    unittest.main()
