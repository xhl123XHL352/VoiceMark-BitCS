from registry_eval import decide, classify
def test_ambiguity_and_threshold():
    bits='0'*16
    alt='1'*16
    assert decide(.01,bits,[bits,alt])==0
    assert decide(.009,bits,[bits]) is None
    assert decide(.75,bits,[bits,bits]) is None
    assert decide(.75,bits,['1'+bits[1:]]) is None
    assert decide(.75,bits,['1'+bits[1:]],1)==0
    assert decide(.75,bits,['1'+bits[1:],bits[1:]+'1'],1) is None
def test_no_oracle_decision():
    row=dict(score=.7,clean_score=.8,prediction='0'*16,clean_prediction='0'*16)
    a=classify(row,[0,1],1)
    assert a['exact_pos']=='wrong' and a['exact_neg']=='false_accept'
    assert a['neg_winner']==a['pos_winner']==0

def test_source_distance_is_absolute_per_nibble():
    from app_rules import distance, chunks
    assert distance(chunks('1000'+'0000'*3),chunks('0000'*4))==8
    assert distance(chunks('0111'+'0000'*3),chunks('1000'+'0000'*3))==1
