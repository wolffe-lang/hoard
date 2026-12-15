#!/usr/bin/env python3
"""Small explicit CI tiers: no planner-only pull-request gate. Every tier runs
Linux and the root device leg; full adds macOS."""
import json
import os
import pathlib
import sys


def select(event,payload,ref,requested):
    if event=='pull_request':
        labels={row.get('name') for row in payload.get('pull_request',{}).get('labels',[]) if isinstance(row,dict)}
        return 'full' if 'full-matrix' in labels else 'pr'
    if event=='push' and ref=='refs/heads/trunk':return 'full'
    if event=='schedule':return 'full'
    if event=='workflow_dispatch' and requested in ('pr','full'):return requested
    raise ValueError('event or requested tier does not select a gate')


def legs(tier):
    if tier not in ('pr','full'):raise ValueError('no valid planned tier')
    return dict(tier=tier,linux='true',macos=str(tier=='full').lower(),root=str(tier!='full').lower())


def verdict(tier,jobs):
    if tier not in ('pr','full'):raise ValueError('no valid planned tier')
    required={'linux','root-devices'} if tier=='pr' else {'linux','macos','root-devices'}
    for name in ('linux','macos','root-devices'):
        expected='success' if name in required else 'skipped'
        if jobs.get(name,{}).get('result')!=expected:raise ValueError(name+' did not finish as planned ('+expected+')')


def main():
    if sys.argv[1:]==['verdict']:
        tier=os.environ.get('PLANNED_TIER','');verdict(tier,json.loads(os.environ.get('NEEDS_JSON','{}')))
        print('PASS ci-tier-verdict tier='+tier)
        return
    if sys.argv[1:]:raise ValueError('unknown planner arguments')
    path=os.environ.get('GITHUB_EVENT_PATH');payload=json.loads(pathlib.Path(path).read_text()) if path else {}
    tier=select(os.environ.get('GITHUB_EVENT_NAME',''),payload,os.environ.get('GITHUB_REF',''),os.environ.get('REQUESTED_TIER',''))
    values=legs(tier)
    print('tiers: event='+os.environ.get('GITHUB_EVENT_NAME','')+' '+' '.join(k+'='+v for k,v in values.items()))
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'],'a') as f:
            for key,value in values.items():f.write(key+'='+value+'\n')

if __name__=='__main__':
    try:main()
    except (ValueError,OSError) as error:
        print('FAIL ci-tier-plan: '+str(error),file=sys.stderr);raise SystemExit(1)
