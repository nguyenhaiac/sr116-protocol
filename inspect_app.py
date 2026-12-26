import io, re, sys, zipfile
from pathlib import Path
from loguru import logger
logger.remove()
from androguard.core.dex import DEX
sys.stdout.reconfigure(errors='replace')
with zipfile.ZipFile(Path.home()/'Downloads/LoraFit_1.1.29-gp_APKPure.xapk') as package:
    for apk in ('config.arm64_v8a.apk','com.wq.lorafit.apk'):
        z=zipfile.ZipFile(io.BytesIO(package.read(apk)))
        if len(sys.argv)>1 and apk.startswith('config'): continue
        for n in z.namelist():
            if n.endswith(('.dex','.so','.js')):
                b=z.read(n)
                if len(sys.argv)==1:
                    print(n,[x[:100] for x in re.findall(rb'[ -~]{4,}',b) if re.search(rb'33f4|56ff|ff12|fefc|record.*file|file.*record|opus|voice.*(sync|file)|blecommand',x,re.I)][:45])
                if n.endswith('.dex') and len(sys.argv)>1 and re.search(sys.argv[1],n):
                    d=DEX(b)
                    for c in d.get_classes():
                        if not re.search(sys.argv[2],c.get_name(),re.I): continue
                        for m in c.get_methods():
                            if not re.search(sys.argv[3],m.get_name(),re.I): continue
                            if len(sys.argv)>5:
                                from collections import deque
                                previous=deque(maxlen=6)
                                for off,i in m.get_instructions_idx():
                                    if not i.get_name().startswith(('const','invoke','move','iget','sget')): continue
                                    line=i.get_name()+' '+i.get_output()
                                    if re.search(sys.argv[5],line): print(c.get_name(),m.get_name(),*previous,line,sep='\n')
                                    previous.append(line)
                                continue
                            print(c.get_name(),m.get_name(),m.get_descriptor())
                            if len(sys.argv)>4:
                                for off,i in m.get_instructions_idx():
                                    if i.get_name()=='packed-switch':
                                        table=m.get_code().get_bc().get_ins_off(off+i.get_ref_off()*2)
                                        print('switch',dict(zip(map(hex,table.get_keys()),[off+2*k for k in table.get_targets()])))
                                    line=i.get_name()+' '+i.get_output()
                                    if re.search(sys.argv[4],line,re.I): print(off,line)
