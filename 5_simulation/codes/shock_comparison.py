"""Same policies and nominal net budget with and without the import price shock.
Only population aggregates are written. Entry into poverty is classified under
the unsupported shock before either policy is applied.
"""
import json
import numpy as np
import pandas as pd
from common import OUT, configurations, cge, SEED, dump
import micro_simulation as ms
import policy_model as pm


def main():
    cfg = configurations()['main']
    base = pm.build(cfg)
    cge.solve_model(base)
    shock = pm.shock_model(base,cfg)
    budget = pm.gdp(base)*cfg['budget']
    old = ms.dump
    ms.dump = lambda *args, **kwargs: None
    try:
        micro, hh, persons = ms.prepare_micro(base)
        mask, scores, _, report = ms.fit_pmt(micro,hh,persons)
    finally:
        ms.dump = old
    w = micro['pw']
    none = np.zeros(len(w))
    all_people = np.ones(len(w))
    eligible = (micro['group']<2).astype(float)
    policies = {'unsupported':none, 'perfect_targeting':eligible, 'pmt':mask,
                'universal_cash':all_people, 'price_support':none}
    # Exact coverage extension uses the original out-of-fold PMT order.
    star = json.loads((OUT/'diagnostics/pmt_coverage_optimization_final.json').read_text(encoding='utf8'))['optimum']['coverage_pct']
    policies['pmt_at_main_minimum'] = ms.exact_mask(w,np.argsort(scores,kind='stable'),w.sum()*star/100)
    def real_income(state,a):
        prices,_ = ms.consumption_system(state,micro)
        disp = (1-micro['tax'])*(state['w']*micro['L']+state['r']*micro['K']+state['factor_index']*micro['R'])
        transfer = state['net_cash']*micro['size']/(w@a) if state['net_cash'] else 0.
        scale = micro['income_scale']*micro['equiv']*prices
        return disp/scale,(disp+transfer)/scale
    line = micro['poverty_line']
    initial = micro['income']/micro['equiv']<line
    after = real_income(pm.snapshot(shock,base),none)[0]<line
    entry = (~initial)&after
    groups = {'initial_poor':initial,'newly_poor':entry,'other':(~initial)&(~entry)}
    aggregate, incidence, gaps, checks = [],[],{},[]
    for environment,ref in [('no_shock',base),('joint_shock',shock)]:
        for name,a in policies.items():
            if name=='unsupported':
                st = pm.snapshot(ref,base)
            else:
                price = name=='price_support'
                shares = ms.group_shares(micro,all_people if price else a)
                pol,diag = pm.policy_model(ref,cfg,'price' if price else 'cash',shares,budget)
                checks.append(dict(environment=environment,policy=name,
                    sam_gap_trillion_tl=pm.check_policy_sam(pol),**diag))
                st = pm.snapshot(pol,base,shares=shares,reference_sg=pm.pyo.value(ref.Sg))
                assert abs(st['macro']['net_cost_gdp_pct']-.5)<1e-8
            v,_,gap = ms.household_outcomes(st,micro,a)
            aggregate.append(dict(environment=environment,policy=name,
                net_cost_billion_try=st['macro']['net_fiscal_cost_trillion_tl']*1000,
                **{k:v[k] for k in ['fgt0_pct','fgt1_pct','fgt2_pct']}))
            if environment=='joint_shock':
                y0,y1 = real_income(st,a)
                poor = (1-a)*(y0<line)+a*(y1<line)
                gaps[name]=gap
                for group,indicator in groups.items():
                    weight = w*indicator
                    incidence.append(dict(policy=name,group=group,population_pct=100*weight.sum()/w.sum(),
                        cash_receipt_pct=100*weight@a/weight.sum(),
                        below_line_pct=100*weight@poor/weight.sum(),
                        national_gap_contribution_pp=weight@gap/w.sum()))
    levels = pd.DataFrame(aggregate)
    detail = pd.DataFrame(incidence)
    fixed = pd.read_csv(OUT/'tables/main/Table1_main_policy_results.csv').set_index('policy')
    for row in levels.itertuples():
        if row.environment=='joint_shock':
            assert abs(row.fgt1_pct-detail.loc[detail.policy==row.policy,'national_gap_contribution_pp'].sum())<1e-9
            if row.policy!='pmt_at_main_minimum':
                k='shock' if row.policy=='unsupported' else row.policy
                assert abs(row.fgt1_pct-fixed.loc[k,'fgt1_pct'])<1e-8
    z=levels.pivot(index='environment',columns='policy',values='fgt1_pct')
    d=z.pmt-z.universal_cash
    rng=np.random.default_rng(SEED)
    boot=[]
    for _ in range(1000):
        wt=w*rng.exponential(size=len(w))
        boot.append((wt*entry)@(gaps['pmt']-gaps['universal_cash'])/wt.sum())
    for filename,frame in [('shock_comparison',levels),('poverty_entry',detail)]:
        frame.to_csv(OUT/f'tables/{filename}.csv',index=False,float_format='%.13g')
    dump(OUT/'diagnostics/shock_comparison.json',dict(
        pmt_minus_universal_pp=d.to_dict(),shock_interaction_pp=d.joint_shock-d.no_shock,
        entry_sample_households=int(entry.sum()),entry_population_million=w[entry].sum()/1e6,
        conditional_entry_contribution_contrast_pp=np.quantile(boot,[.025,.975]),
        checks=checks))
    print('Same-budget comparison verified',d.to_dict(),flush=True)


if __name__=='__main__':
    main()
