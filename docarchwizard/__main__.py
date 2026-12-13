import argparse
import json

def main():
    parser = argparse.ArgumentParser(description='DocArchWizard synthetic audit prototype')
    parser.add_argument('--demo', action='store_true', help='Run deterministic synthetic cases without Qt')
    args = parser.parse_args()
    if args.demo:
        from .fixtures import CASES, run_case
        for name in CASES:
            print(json.dumps({'case': name, **run_case(name).to_dict()}))
        return 0 if all(run_case(name).clean == (name == 'Clean comparison') for name in CASES) else 1
    from .ui import launch
    return launch()

if __name__ == '__main__':
    raise SystemExit(main())
