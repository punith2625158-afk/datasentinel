import unittest
import numpy as np
from experiment import design,audit

class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.p=np.array([[0,1],[1,0],[1,1],[0,0]])
        self.g=np.ones((4,3),bool)
        self.y=np.array([1,0,1,0])
    def test_bad_inputs(self):
        for p,g in [(self.p+2,self.g),(self.p,self.g[:,:2]),(self.p,np.zeros_like(self.g))]:
            with self.assertRaises(ValueError):design(p,g)
    def test_invalid_budget_method_and_labels(self):
        for y,method,budgets in [(self.y,'unknown',[1]),(self.y,'casea',[5]),(self.y+2,'casea',[1])]:
            with self.assertRaises(ValueError):audit(self.p,self.g,y,0,method,budgets)
    def test_full_census_resolves_all_methods(self):
        for method in ('uniform','disagreement','static','casea'):
            r,*_=audit(self.p,self.g,self.y,0,method,[4])
            self.assertTrue(r[4]['all_decided'])
            self.assertTrue(r[4]['coverage'])
            self.assertFalse(r[4]['false_accept'])
