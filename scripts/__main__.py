"""Short entry points for the dynamic material pipeline. Keep old module CLIs usable."""
import runpy
import sys

COMMANDS = {
    'audit': ('audit_project', 'Recompute metrics from CSV, add --assets for local SHA-256'),
    'encode': ('local_time', 'Encode spatial coefficients, use fit --full-only for PCA8'),
    'decode': ('time_gates', 'Fit response tables or restore a material at a given time'),
    'score': ('eval_time_gates', 'Score five decoders at held-out times'),
    'pack': ('godot_adaptive_pack', 'Build four engine bundles'),
    'engine-report': ('godot_adaptive_report', 'Summarize viewport captures and timings'),
    'street-report': ('street_report', 'Summarize the full street scene'),
}


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help'):
        print('LatentTex | python -m scripts COMMAND [--help]')
        for name, (_, description) in COMMANDS.items():
            print(f'  {name:16}{description}')
        return
    command = sys.argv.pop(1)
    if command not in COMMANDS:
        raise SystemExit('Unknown command. Run python -m scripts --help')
    runpy.run_module('scripts.'+COMMANDS[command][0], run_name='__main__', alter_sys=True)


if __name__ == '__main__':
    main()
