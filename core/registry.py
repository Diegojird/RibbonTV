"""Local device registry and bounded, explicitly requested IPv4 discovery."""
import json
import subprocess
import sys
import socket
from concurrent.futures import ThreadPoolExecutor
from ipaddress import IPv4Interface, IPv4Network
from core.devices import endpoint

def load_records(raw):
    try:
        values=json.loads(raw or '{}')
    except (ValueError,TypeError):
        return {}
    if not isinstance(values,dict):
        return {}
    result={}
    for key,item in list(values.items())[:100]:
        try:
            if endpoint(key)!=key or not isinstance(item,dict):
                continue
            result[key]={'name':str(item.get('name',''))[:80], 'model':str(item.get('model',''))[:80]}
        except (ValueError,TypeError,AttributeError):
            pass
    return result

def adapters():
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
    if sys.platform=='win32':
        cmd=['powershell.exe','-NoProfile','-NonInteractive','-Command',
             'Get-NetIPAddress -AddressFamily IPv4 | Where-Object {$_.AddressState -eq "Preferred" -and $_.PrefixLength -lt 32} | Select-Object IPAddress,PrefixLength | ConvertTo-Json -Compress']
        out=subprocess.run(cmd,capture_output=True,text=True,timeout=8,creationflags=flags,check=True)
        raw=json.loads(out.stdout or '[]')
        if isinstance(raw,dict): raw=[raw]
        return [f'{row["IPAddress"]}/{row["PrefixLength"]}' for row in raw]
    out=subprocess.run(['ip','-j','-4','addr','show','up'],capture_output=True,text=True,timeout=5,check=True)
    return [f'{a["local"]}/{a["prefixlen"]}' for row in json.loads(out.stdout) for a in row.get('addr_info',[]) if a.get('family')=='inet']

def targets(addresses):
    """At most 2 adjacent /24-sized ranges, never outside the actual local mask."""
    networks={}
    own=set()
    for raw in addresses:
        try:
            iface=IPv4Interface(raw)
            endpoint(str(iface.ip))
            own.add(str(iface.ip))
            net=iface.network if iface.network.prefixlen>=24 else IPv4Network(f'{iface.ip}/24',strict=False)
            networks[str(net)]=net
        except ValueError:
            continue
    return [str(ip) for net in list(networks.values())[:2] for ip in net.hosts() if str(ip) not in own][:508]

def scan(addresses, probe=None):
    def tcp(ip):
        try:
            with socket.create_connection((ip,5555),timeout=.20):
                return True
        except OSError:
            return False
    probe=probe or tcp
    ips=targets(addresses)
    with ThreadPoolExecutor(max_workers=32) as workers:
        return [f'{ip}:5555' for ip,open_ in zip(ips,workers.map(probe,ips)) if open_]
