"""Package the source, this run's evidence and final PDFs for submission."""
import shutil, subprocess, sys, zipfile
from pathlib import Path

root=Path(__file__).resolve().parents[1]
run=Path(sys.argv[1]).resolve()
dest=root/'Submission_Kubernetes_Хмелевской.zip'
# An independent local Git snapshot includes the resolved go.sum from this run.
snapshot=root/'.tools'/('submission-repo-'+run.name)
snapshot.mkdir(parents=True,exist_ok=True)
for p in root.rglob('*'):
    if not p.is_file(): continue
    rel=p.relative_to(root)
    if any(part in ('.git','.tools','results','reports','verification','__pycache__') for part in rel.parts): continue
    if p.suffix in ('.zip','.exe','.kubeconfig','.bundle','.pdf'): continue
    target=snapshot/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,target)
def git(*args):
    subprocess.run(['git','-C',str(snapshot),*args],check=True)
git('init','-q')
git('add','.')
head=subprocess.run(['git','-C',str(snapshot),'rev-parse','--verify','HEAD'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode
changed=subprocess.run(['git','-C',str(snapshot),'diff','--cached','--quiet']).returncode
if head!=0 or changed!=0:
    git('-c','user.name=Хмелевской Дмитрий Анатольевич','-c','user.email=student@localhost','commit','-qm','Local Kubernetes lab with resolved dependencies')
bundle=run/'source.bundle'
git('bundle','create',str(bundle),'--all')
with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
    for p in root.rglob('*'):
        if not p.is_file(): continue
        rel=p.relative_to(root)
        if any(part in ('.git','.tools','__pycache__') for part in rel.parts): continue
        if p.suffix in ('.zip','.exe','.kubeconfig'): continue
        if rel.parts[0]=='results' and p.parent!=run and run not in p.parents: continue
        if p.name.startswith('Draft_'): continue
        z.write(p,'go-kubernetes-local/'+str(rel).replace('\\','/'))
print(dest)
