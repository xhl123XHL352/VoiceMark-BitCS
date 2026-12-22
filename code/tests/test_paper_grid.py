"""Offline validation of the independent paper-table exporter."""
from collections import defaultdict
from pathlib import Path
import pytest
from vmkit.common import digest
from paper_grid import (measure, summarize, comparison, verify_file, METHODS,
                        EDIT, QMETHODS, MODELS, merge)

def test_tie_and_corrupt_record():
    r=dict(watermark='0'*16,bit_errors=3,message_exact=False,bit_acc=13/16,far_expected=.5)
    assert measure('0'*16,'0'*13+'111','abc',r)==[13,16,0,.5,1]
    r['far_expected']=0
    with pytest.raises(AssertionError):measure('0'*16,'0'*13+'111','abc',r)

def test_failed_decode_is_never_guessed():
    r=dict(method='WavMark',watermark='0'*16,message_exact=False,status='no_payload',bit_acc=None,far_expected=None)
    assert measure('0'*16,None,'x',r)==[0,0,0,0.,0]
    r['method']='VoiceMark'
    with pytest.raises(AssertionError):measure('0'*16,None,'x',r)

def fixture_groups():
    return defaultdict(list,{(e,m):[[16,16,1,0,1],[16,16,1,0,1]]
                    for e in (*EDIT,*MODELS.values()) for m in METHODS})

def test_group_counts_and_missing_payload():
    groups=fixture_groups()
    assert len(groups)==52
    groups['band','WavMark'][0]=[0,0,0,0.,0]
    rows=summarize(groups)
    assert len(rows)==40
    r=next(x for x in rows if x['experiment']=='filter' and x['method']=='WavMark')
    assert (r['attempts'],r['decoded'],r['exact'])==(6,5,5)
    assert r['bit_acc'] is None and r['far_expected'] is None
    assert [x['attempts'] for x in rows if x['experiment']=='amplitude']==[4]*4
    del groups['mp3','Timbre']
    with pytest.raises(AssertionError):summarize(groups)

def test_paper_references_and_unmeasured_conditions():
    rows=summarize(fixture_groups(),full=False)
    vals={m:(2,[2.1,1.9,.93]) for m in QMETHODS}
    table=comparison(rows,{'libri32':vals,'vctk12':vals})
    assert len(table)==108
    assert all(r['measured'] is None for r in table if r['metric']=='SMOS')
    assert len([r for r in table if r['measured'] is None])==6+6+4
    assert next(r['delta'] for r in table if r['table']==1 and r['method']=='VoiceMark' and
                r['experiment']=='F5-TTS' and r['metric']=='ACC')==.021

def test_allow_only_expected_audio(tmp_path):
    f=tmp_path/'sample.flac'
    f.write_bytes(b'payload')
    data=tmp_path/'data'
    data.mkdir()
    sha=digest(f)
    verify_file(tmp_path,f.name,sha)
    with pytest.raises(AssertionError):verify_file(data,'../sample.flac',sha)
    f.write_bytes(b'wrong')
    with pytest.raises(AssertionError):verify_file(tmp_path,f.name,sha)

def test_reject_missing_or_corrupt_jobs(tmp_path,monkeypatch):
    monkeypatch.setattr('paper_grid.expected',lambda path: [('vctk-000',[])])
    with pytest.raises(RuntimeError,match='Missing validated job'):merge(tmp_path)
    with pytest.raises(RuntimeError,match='No finished grid jobs'):merge(tmp_path,True)
    d=tmp_path/'grid'/'vctk-000'
    d.mkdir(parents=True)
    (d/'checked.json').write_text('{}')
    monkeypatch.setattr('paper_grid.sign',lambda *args: {'different':True})
    with pytest.raises(AssertionError):merge(tmp_path)
