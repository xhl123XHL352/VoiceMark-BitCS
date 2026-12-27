"""Text policy and audit arithmetic. No synthetic speech observations are written by these tests."""
from pathlib import Path
import sys,unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from studio.live import sentence,infer_language
from lab.content import tokens,distance
from lab.scale_v2 import CHANGED
from lab.trial import manifest
from sentence_case import norm
from vmkit.common import read_jsonl

class TextPolicy(unittest.TestCase):
    def test_unchanged(self):
        for s in ("Hello World","NASA","这里有一台 CPU。","SyntHesis works","Ça MARCHE"):
            self.assertEqual(sentence(s),s)
        self.assertEqual(len(sentence("A "+"B"*158)),160)

    def test_normalized(self):
        for x,y in (("ONE TWO","One two."),("I CAN'T!","I can't!"),("TWO WORDS?","Two words?")):
            self.assertEqual(sentence(x),y)
            self.assertEqual(sentence(y),y)
            self.assertEqual(tokens(x,"en"),tokens(y,"en"))

    def test_reference_words(self):
        extra=read_jsonl(ROOT/"lab/clone_text.jsonl")
        groups=manifest("libri")+[r for r in extra if r["corpus"] in CHANGED]
        self.assertEqual(len(groups),3330)
        for r in groups:
            for key in ("target_text","ref_text"):
                t=r[key]
                self.assertTrue(t.isupper())
                self.assertEqual(tokens(t,"en"),tokens(norm(t),"en"))

    def test_languages(self):
        self.assertEqual(infer_language("Thank you."),"en")
        self.assertEqual(infer_language("请朗读这段话。"),"zh")
        self.assertIsNone(infer_language("안녕하세요"))
        self.assertIsNone(infer_language("1234"))

    def test_transcripts(self):
        self.assertEqual(distance("LET'S GO", "Let’s go!", "en")["edits"],0)
        self.assertEqual(distance("ONE","two three four","en"),dict(units=1,recognized=3,edits=3))
        self.assertEqual(distance("今天。","", "zh")["edits"],2)
        self.assertEqual(distance("Ａ１。","a1", "zh")["edits"],0)
        self.assertEqual(distance("风","風", "zh")["edits"],1)

if __name__=="__main__":unittest.main()
