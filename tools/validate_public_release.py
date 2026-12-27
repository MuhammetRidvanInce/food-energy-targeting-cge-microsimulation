"""Check publication assets without requesting access to confidential microdata."""
from pathlib import Path
import ast,hashlib,json,re,sys
import pandas as pd
from openpyxl import load_workbook

ROOT=Path(__file__).resolve().parents[1]
def main():
    files=[p for p in ROOT.rglob('*') if p.is_file() and '.git' not in p.parts and '__pycache__' not in p.parts]
    assert not any(p.name in ['hane_cd_2024.csv','fert_cd_2024.csv','tuketim_cd_2024.csv','hbs_madde_tanim.csv'] for p in files)
    assert not any(p.suffix.lower() in ['.sav','.dta','.parquet','.pkl','.pickle','.npz','.npy','.docx'] for p in files)
    spreadsheet_count=0;csv_count=0
    for p in files:
        if p.suffix=='.py':ast.parse(p.read_text(encoding='utf-8'))
        if p.suffix=='.ipynb':
            nb=json.loads(p.read_text(encoding='utf-8'))
            for c in nb['cells']:
                if c['cell_type']=='code':
                    assert c['outputs']==[] and c['execution_count'] is None,p
                    ast.parse(''.join(c['source']))
        if p.suffix in ['.py','.json','.md','.txt','.ipynb','.csv'] and p.name!='validate_public_release.py':
            assert not re.search(r'[A-Z]:[\\/](?:Users|Python|Program Files)',p.read_text(encoding='utf-8-sig')),p
        if p.suffix=='.csv':
            df=pd.read_csv(p);csv_count+=1
            assert not set(df.columns)&{'BIRIMNO','FERTNO','YILKULGEL','EFB_OECD','HHB','FAKTOR','household_id','person_id'},p
        if p.suffix=='.xlsx':
            w=load_workbook(p,read_only=True,data_only=True);spreadsheet_count+=1
            for s in w:
                for row in s.iter_rows(values_only=True):
                    for v in row:
                        if isinstance(v,str):assert not re.search(r'[A-Z]:[\\/](?:Users|Python|Program Files)',v),(p,s.title)
            w.close()
    sys.path.insert(0,str(ROOT/'4_cge_model/codes'))
    import cge_model as cge
    bm=cge.load_benchmark();el=cge.load_elasticities()
    assert bm.sam.shape==(78,78) and el.shape[0]==64
    p=ROOT/'5_simulation/outputs/tables/main/Table1_main_policy_results.csv'
    results=pd.read_csv(p).set_index('policy')
    assert abs((results.loc['pmt','fgt1_pct']-results.loc['universal_cash','fgt1_pct'])+.387688149)<1e-7
    sup=ROOT/'publication_tables/supplementary'
    assert len(list(sup.glob('*.xlsx')))==19
    t=ROOT/'5_simulation/outputs/tables'
    d=ROOT/'5_simulation/outputs/diagnostics'
    comparison=pd.read_csv(t/'shock_comparison.csv')
    by_price=comparison.pivot(index='environment',columns='policy',values='fgt1_pct')
    advantage=by_price.universal_cash-by_price.pmt
    assert abs(advantage.joint_shock-advantage.no_shock-0.00024380740218)<1e-9
    assert (comparison.loc[comparison.policy!='unsupported','net_cost_billion_try']-135.457345324).abs().max()<1e-7
    entry=pd.read_csv(t/'poverty_entry.csv')
    contribution=entry.groupby('policy').national_gap_contribution_pp.sum()
    assert (contribution-by_price.loc['joint_shock']).abs().max()<1e-8
    for n in range(1,20):
        file=next(sup.glob(f'S{n}_*.xlsx'))
        assert file.read_bytes()==(t/'supplementary'/file.name).read_bytes(),file
    selected=pd.read_csv(t/'PMT_coverage_robustness_refined_summary.csv')
    sheet=pd.read_excel(next(sup.glob('S16_*.xlsx')),sheet_name='Data')
    audit=json.loads((d/'pmt_coverage_robustness_refined.json').read_text(encoding='utf-8'))
    assert audit['status']=='complete' and audit['completed_case_count']==26
    assert audit['code_sha256']==hashlib.sha256((ROOT/'5_simulation/codes/refine_coverage_robustness.py').read_bytes()).hexdigest()
    assert audit['prior_sha256']==hashlib.sha256((d/'pmt_coverage_robustness.json').read_bytes()).hexdigest()
    assert len(selected)==sheet.selected_choice.notna().sum()==78
    assert len(sheet)==len(pd.read_csv(t/'PMT_coverage_robustness_refined_curves.csv'))
    for name,case in audit['cases'].items():
        assert case['screened_household_boundaries']==11311
        sub=sheet[sheet.configuration==name]
        ref=case['shock_fgt1_pct']
        assert abs(sub.fgt1_pct.min()-case['numerical_minimum']['fgt1_pct'])<1e-8
        for choice in case['selected']:
            row=sub[sub.selected_choice==choice['choice']]
            assert len(row)==1
            row=row.iloc[0]
            published=selected[(selected.configuration==name)&(selected.choice==choice['choice'])]
            assert len(published)==1 and abs(row.coverage_pct-published.iloc[0].coverage_pct)<1e-7
            assert abs(row.fgt1_pct-choice['fgt1_pct'])<1e-8
            assert abs(100*(ref-row.fgt1_pct)/(ref-sub.fgt1_pct.min())-row.selected_retention_pct)<1e-5
            assert not ((sub.coverage_pct>row.coverage_pct+1e-6)&(sub.fgt1_pct<row.fgt1_pct-1e-8)).any()
    if (ROOT/'PACKAGE_MANIFEST.json').exists():
        manifest=json.loads((ROOT/'PACKAGE_MANIFEST.json').read_text(encoding='utf-8'))
        for item in manifest['files']:
            path=ROOT/item['path']
            assert hashlib.sha256(path.read_bytes()).hexdigest()==item['sha256'],item['path']

    for i in range(1,8):
        assert (ROOT/f'5_simulation/outputs/figures/main/fig{i}.png').exists()
        assert (ROOT/f'5_simulation/outputs/figures/supplementary/figS{i}.png').exists()
    report={'status':'passed','csv_files':csv_count,'coverage_cases':len(audit['cases']),'retention_and_minimum_choices':len(selected),'workbooks':spreadsheet_count,'sector_count':64,'sam_accounts':78,
            'elasticity_values':192,'supplementary_tables':19,'main_figures':7,'supplementary_figures':7,
            'raw_microdata_included':False,'notebook_outputs_included':False,'local_absolute_paths_found':False}
    print(json.dumps(report,indent=2))
    return report
if __name__=='__main__':main()
