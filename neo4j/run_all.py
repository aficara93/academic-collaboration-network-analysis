import shutil
import traceback
from datetime import datetime
from common import args_for,connect,write_json
import graph_audit,centrality_revised,community_revised,weight_sensitivity


def main():
    args=args_for('Esportazioni per revisione Scientometrics',sensitivity=True)
    args.output.mkdir(parents=True,exist_ok=True)
    status={'started':datetime.now().isoformat(),'phases':{}}
    def phase(name,func,*params):
        try:
            func(*params)
            status['phases'][name]='completed'
        except Exception as exc:
            status['phases'][name]=f'ERROR: {type(exc).__name__}: {exc}'
            traceback.print_exc()
            print(f'Fase {name} non completata: le altre fasi proseguono.',flush=True)
        finally:
            write_json(args.output/'run_status.json',status)
    try:
        with connect(args) as session:
            phase('audit',graph_audit.run,session,args.output/'audit')
            phase('centrality',centrality_revised.run,session,args.output/'centrality')
            phase('community',community_revised.run,session,args.output/'community')
        if args.skip_sensitivity:
            status['phases']['sensitivity']='skipped'
        elif all(status['phases'].get(k)=='completed' for k in ('audit','centrality')):
            phase('sensitivity',weight_sensitivity.run,args.output)
        else:
            status['phases']['sensitivity']='skipped: missing completed audit/centrality'
    finally:
        status['finished']=datetime.now().isoformat()
        write_json(args.output/'run_status.json',status)
        archive=shutil.make_archive(str(args.output.resolve()),'zip',root_dir=args.output)
        print('\nRisultati (anche se parziali):',archive,flush=True)
        print(status['phases'],flush=True)


if __name__=='__main__':
    main()
