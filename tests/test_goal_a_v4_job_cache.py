"""The v4 upload cache is scoped by the whole task and configuration."""
from rladpath.api.grounded_v4_jobs import cache_key, classify_termination


def test_cache_key_includes_model_dataset_goal_endpoints_and_configuration():
    kwargs={'dataset_sha256':'a'*64,'model_version':'v4-test','goal':'goal-a','entry':'start','target':'target',
            'config_sha256':'b'*64,'source_sha256':'c'*64,'horizon_cap':8,'seed':1,'manifest_seed':20261104}
    key=cache_key(**kwargs)
    assert len(key)==64 and cache_key(**kwargs)==key
    for field,value in [('dataset_sha256','d'*64),('model_version','v3'),('goal','other'),('entry','other'),
                        ('target','other'),('config_sha256','e'*64),('source_sha256','f'*64),('horizon_cap',7),
                        ('seed',2),('manifest_seed',20261105)]:
        assert cache_key(**{**kwargs,field:value})!=key
    assert cache_key(**kwargs,profile_sha256='1'*64)!=cache_key(**kwargs,profile_sha256='2'*64)


def test_exit_code_alone_does_not_imply_voluntary_nonzero_exit():
    assert classify_termination(1,None,False,None)=='unknown'
    assert classify_termination(0,None,False,None)=='unknown'
    assert classify_termination(0,None,True,None)=='completed'
    assert classify_termination(1,'memory_guard',False,None)=='memory_guard'
    assert classify_termination(1,None,False,{'code':'worker_exception'})=='python_exception'
