import unittest
import numpy as np
from scipy.stats import hypergeom
from experiment import bounds,design,project,audit

class Tests(unittest.TestCase):
    def test_hypergeometric_bounds(self):
        for N in range(1,13):
            for K in range(N+1):
                for n in range(1,N+1):
                    failure=0.
                    for s in range(max(0,n-(N-K)),min(n,K)+1):
                        l,u=bounds(N,n,s,1)
                        self.assertLessEqual(l,u)
                        if not l<=K<=u:failure+=hypergeom.pmf(s,N,K,n)
                    self.assertLessEqual(failure,.05/(n*(n+1))+1e-12)
    def test_full_pool_constraints(self):
        rng=np.random.default_rng(3); y=rng.integers(0,2,100);p=rng.integers(0,2,(100,4));g=np.column_stack([np.ones(100,bool),rng.random(100)<.5,rng.random(100)<.5]);ids,N,A,c=design(p,g);k=np.array([y[x].sum() for x in ids]);l,u=project(A,c,k,k)
        for j in range(1,4):
            improvement=(p[:,j]==y).astype(int)-(p[:,0]==y).astype(int)
            harm=((p[:,0]==y)&(p[:,j]!=y)).mean()
            expected=[improvement.mean()+.01,improvement[g[:,1]].mean()-.02,improvement[g[:,2]].mean()+.02,.06-harm]
            np.testing.assert_allclose(l[j-1],expected,atol=1e-12)
        np.testing.assert_allclose(l,u)
    def test_all_agree_no_labels_needed(self):
        p=np.zeros((10,3),int);g=np.ones((10,3),bool);y=np.arange(10)%2;result,truth,*_=audit(p,g,y,0,'casea',[0])
        self.assertFalse(truth.any());self.assertTrue(result[0]['all_decided']);self.assertFalse(result[0]['certified'])
if __name__=='__main__':unittest.main()
