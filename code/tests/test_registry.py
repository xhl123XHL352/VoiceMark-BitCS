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


def test_paired_boundaries_and_repeated_code():
    from paired_rules import decisions, chunks
    query = "0"*16
    repeated = [chunks(query)]*2
    assert decisions(.009, query, repeated) == (None,)*4
    assert decisions(.01, query, repeated) == (0, None, 0, None)
    assert decisions(.01, query, [chunks("1001" + "0"*12)]) == (0, 0, None, None)
    assert decisions(.01, query, [chunks("1010" + "0"*12)]) == (None,)*4
    assert decisions(.01, query, [chunks("0"*15+"1"), chunks(query)]) == (1, 1, 1, 1)


def test_nearest_rule_on_unmarked_example():
    from paired_rules import decisions, chunks
    pred = "0010101001110001"
    target = "0011101001100101"
    assert decisions(.828, pred, [chunks(target)]) == (0, 0, None, None)
    assert decisions(.828, pred, [chunks(target)]*2) == (0, None, None, None)
