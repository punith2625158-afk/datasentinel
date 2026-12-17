"""Generate the editable 10-slide company-style technical deck."""
import sys
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE

p=Presentation();p.slide_width=Inches(13.333);p.slide_height=Inches(7.5)
NAVY='13263D';WHITE='FFFFFF';INK='142C42';MUTED='476073';TEAL='007D80';PALE='EAF4F4';GRAY='E9EEF2';AMBER='A65D16'
def rgb(c):return RGBColor.from_string(c)
def rect(s,x,y,w,h,c):
    a=s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x),Inches(y),Inches(w),Inches(h));a.fill.solid();a.fill.fore_color.rgb=rgb(c);a.line.fill.background();style=a._element.find("{http://schemas.openxmlformats.org/presentationml/2006/main}style")
    if style is not None:a._element.remove(style)
    return a
def txt(s,x,y,w,h,t,size=21,color=INK,bold=False):
    f=s.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h)).text_frame;f.clear();f.word_wrap=True;f.margin_left=f.margin_right=f.margin_top=f.margin_bottom=0
    for i,line in enumerate(t.split('\n')):
        q=f.paragraphs[0] if i==0 else f.add_paragraph();q.text=line;q.font.name='Arial';q.font.size=Pt(size);q.font.bold=bold;q.font.color.rgb=rgb(color);q.space_after=Pt(5)
    return f
def slide(n,title,sub):
    s=p.slides.add_slide(p.slide_layouts[6]);s.background.fill.solid();s.background.fill.fore_color.rgb=rgb(WHITE);rect(s,0,0,13.333,.13,TEAL)
    txt(s,.65,.38,12.1,.66,title,36,INK,True);txt(s,.67,1.15,12,.55,sub,19,MUTED)
    rect(s,.65,7.04,12.03,.015,GRAY);txt(s,.66,7.14,10,.2,'REPAIRLENS X  /  TECHNICAL PRODUCT REVIEW',10,MUTED,True);txt(s,12.1,7.12,.6,.26,f'{n:02}/10',11,MUTED,True);return s
def card(s,x,y,w,h,heading,body,metric=None):
    rect(s,x,y,w,h,PALE);rect(s,x,y,.07,h,TEAL);txt(s,x+.23,y+.18,w-.46,.5,heading,19,TEAL,True)
    if metric:
        txt(s,x+.23,y+.68,w-.46,.74,metric,36,INK,True)
        if body:txt(s,x+.23,y+1.47,w-.46,max(.43,h-1.53),body,17 if h<2.3 else 19,INK)
    elif body:txt(s,x+.23,y+.83,w-.46,h-.95,body,21,INK)
def note(s,t):txt(s,.68,6.57,12,.4,t,15,MUTED)
def grid(s,rows,widths,x=.68,y=1.95,rh=.76):
    for i,row in enumerate(rows):
        xx=x
        for j,(v,w) in enumerate(zip(row,widths)):
            rect(s,xx,y+i*rh,w-.025,rh-.025,NAVY if i==0 else (PALE if i%2 else GRAY))
            txt(s,xx+.13,y+i*rh+.12,w-.26,rh-.14,v,16 if i else 17,WHITE if i==0 else INK,i==0 or j==0);xx+=w
s=p.slides.add_slide(p.slide_layouts[6]);s.background.fill.solid();s.background.fill.fore_color.rgb=rgb(NAVY);rect(s,.7,.75,.13,5.65,TEAL)
txt(s,1.05,.86,11.6,.38,'MODEL GOVERNANCE  /  RESEARCH PROTOTYPE',17,'8EDADB',True);txt(s,1.03,1.55,11.5,1.15,'RepairLens X',66,WHITE,True);txt(s,1.06,2.85,11.5,1.2,'A label-efficient release gate\nfor machine learning model updates',34,WHITE,True);txt(s,1.08,4.45,11,.65,'CASEA  |  Constraint-Aware Shared Evidence Allocation',21,'8EDADB');txt(s,1.08,6.02,11.5,.6,(sys.argv[2] if len(sys.argv)>2 else 'Academic project  |  Research prototype'),24,WHITE,True)
s=slide(2,'Abstract','Make safer model-update decisions with a limited annotation budget.')
card(s,.67,1.92,3.85,3.9,'PROBLEM','Average accuracy can hide subgroup regressions. Fully labeling a new audit set is costly.');card(s,4.73,1.92,3.85,3.9,'SOLUTION','Share labels across competing models. Select records that resolve uncertain release criteria.');card(s,8.79,1.92,3.85,3.9,'EVIDENCE','240 benchmark trajectories across three datasets; 16 local tests passed.','240');note(s,'Scope: fixed binary-classification audit pools; not a clinical or future-data guarantee.')
s=slide(3,'Background & literature review','Research foundations and the proposed contribution.')
grid(s,[['Prior work','Established method','RepairLens X focus'],['Waudby-Smith & Ramdas (2020)','Sampling without replacement; confidence sequences','Simultaneous repair constraints'],['Kossen et al. (2021)','Active testing for efficient model evaluation','Acceptance decisions, not just error estimation'],['Kay et al. (2025)','Consensus-driven active model selection','Shared evidence across subgroup and new-error criteria']],[3.0,4.4,4.55],rh=1.0);note(s,'Proposed extension; independent novelty assessment remains open.')
s=slide(4,'Problem statement & research gap','A model with better overall accuracy can still regress on a subgroup.')
grid(s,[['Illustrative example','Baseline','Repair A','Repair B'],['Overall','90%','93%','92%'],['Target group','62%','84%','79%'],['Other group','91%','76%','91%']],[4.0,2.6,2.6,2.75],rh=.75)
card(s,.68,5.2,5.88,1.13,'REPAIR A  |  −15 pp other-group change','',None);card(s,6.79,5.2,5.88,1.13,'REPAIR B  |  0 pp other-group change','',None);note(s,'Gap: allocation of a shared labeling budget across competing repairs and acceptance constraints.')
s=slide(5,'Product objectives & release policy','Four predeclared checks; all must pass to accept a candidate.')
for i,(a,b,c) in enumerate([('OVERALL CHANGE','≥ −1 pp','Limit overall accuracy regression.'),('TARGET GROUP','≥ +2 pp','Require target improvement.'),('OTHER GROUP','≥ −2 pp','Limit subgroup regressions.'),('NEW ERRORS','≤ 6%','Cap newly introduced errors.')]):
    card(s,.68+(i%2)*6.1,1.84+(i//2)*2.28,5.85,2.12,a,c,b)
note(s,'Illustrative thresholds, fixed before auditing. pp = percentage points.')
s=slide(6,'Architecture & CASEA methodology','The audit service receives predictions, not unrevealed labels.')
for i,(a,b) in enumerate([('01  INGEST','Frozen prediction matrix + group membership'),('02  STRATIFY','Joint predictions and group membership'),('03  ACQUIRE','Score unresolved constraints; request a label'),('04  INFER','Update exact finite-pool confidence bounds')]):card(s,.68+i*3.08,1.9,2.93,2.65,a,b)
for i,(a,b,c) in enumerate([('ACCEPT','All lower slacks ≥ 0',TEAL),('REJECT','Any upper slack < 0',AMBER),('ABSTAIN','Insufficient evidence',MUTED)]):
    x=.68+i*4.06;rect(s,x,4.85,3.85,1.18,c);txt(s,x+.16,5.03,3.53,.32,a,19,WHITE,True);txt(s,x+.16,5.42,3.53,.4,b,16,WHITE)
txt(s,.68,4.58,12,.25,'Score = uncertainty × normalized constraint impact ÷ (labels acquired + 1)',15,TEAL,True);note(s,'Hypergeometric inversion; α/[2Hn(n+1)] per tail gives simultaneous 95% fixed-pool coverage.')
s=slide(7,'Datasets & implementation','Python research engine plus a local API integration layer.')
for i,(a,b) in enumerate([('DIGITS','899 audit rows'),('WINE','89 audit rows'),('BREAST CANCER','285 audit rows')]):card(s,.68+i*4.07,1.91,3.88,1.65,a,b)
card(s,.68,3.82,5.85,2.48,'ENGINE','NumPy, SciPy, scikit-learn; four candidate classifiers; four sampling policies.');card(s,6.78,3.82,5.85,2.48,'SERVICE','FastAPI, label requests, validation, budget controls, confidence reports, Docker configuration.');note(s,'Evaluation: 3 datasets × 2 splits × 4 policies × 10 seeds = 240 trajectories.')
s=slide(8,'Working prototype','Verified API demo: Wine split 42, seed 42, 89 records, budget 8.')
rect(s,.68,1.88,6.25,4.37,NAVY);txt(s,.94,2.1,5.7,.4,'LOCAL API DEMO  /  ACTUAL RUN',16,'8EDADB',True);txt(s,.94,2.79,5.7,3.05,'POST /audits\nPOST /audits/{id}/next\nPOST /audits/{id}/labels\nGET  /audits/{id}\n\n16 local tests: PASS',22,WHITE)
card(s,7.18,1.88,5.48,1.98,'LABELS ACQUIRED','89-record pool','8 / 89');card(s,7.18,4.06,5.48,2.19,'DECISION REPORT','Candidates 1–3 accepted; candidate 4 rejected.');note(s,'Demo command: python demo_api.py. A local research service, not a public deployment.')
s=slide(9,'Experimental results','Share of ten runs certifying ≥1 feasible candidate at the specified budget.')
grid(s,[['Dataset / labels','Uniform','Disagree','Static','CASEA'],['Wine 42 / 8','0%','10%','0%','100%'],['Digits 42 / 134','0%','60%','100%','100%'],['Digits 73 / 134','0%','0%','100%','0%'],['Cancer 73 / 28','0%','0%','100%','100%']],[4.0,2,2,2,1.95],rh=.70)
card(s,.68,5.64,5.85,.68,'0 observed false acceptances','');card(s,6.78,5.64,5.85,.68,'Static wins on Digits split 73','');note(s,'Selected exploratory checkpoints; no claim of universal superiority or zero future risk.')
s=slide(10,'Conclusion & references','A validated research prototype with a defined path to production.')
card(s,.68,1.9,5.85,2.4,'DELIVERED','CASEA research engine, API demo, 16 local tests and a reproducible benchmark.');card(s,6.78,1.9,5.85,2.4,'NEXT RELEASE','Authentication, persistent audit logs, independent statistical validation and load testing.')
txt(s,.68,4.56,11.9,.4,'SELECTED REFERENCES',19,TEAL,True);txt(s,.68,5.08,12,1.33,'Waudby-Smith & Ramdas (2020) — Confidence sequences for sampling without replacement\nKossen et al. (2021) — Active Testing: Sample-Efficient Model Evaluation\nKay et al. (2025) — Consensus-Driven Active Model Selection',16,INK);note(s,'Source: github.com/punith2625158-afk/datasentinel/tree/repairlens-x')
p.save(sys.argv[1] if len(sys.argv)>1 else 'RepairLens_X_Company.pptx')
