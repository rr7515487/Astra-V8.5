"""Interactive opt-in only, verify prerequisites before foreground Serve."""
import http.client
import json
import subprocess
import sys
from pathlib import Path


def inspect_state(state,config):
    if state.get('BackendState')!='Running' or not state['Self'].get('Online'):
        return '请先连接 Tailscale'
    if not state.get('CurrentTailnet',{}).get('MagicDNSEnabled'):
        return '请先检查 MagicDNS'
    if not state.get('CertDomains'):
        return '没有 HTTPS 证书域名。请先确认域名公开风险，由网络管理员启用 HTTPS。'
    if '"8443"' in json.dumps(config):
        return '8443 已使用，未覆盖任何转发。'
    if '18785' in json.dumps(config):
        return '请先停止指向 18785 的旧转发，避免同时保留 HTTP。'
    return ''


def main():
    state=json.loads(subprocess.check_output(['tailscale','status','--json']))
    config=json.loads(subprocess.check_output(['tailscale','serve','status','--json']))
    error=inspect_state(state,config)
    if error:
        print(error)
        return 1
    c=http.client.HTTPConnection('127.0.0.1',18785,timeout=3)
    try:
        c.request('GET','/app.js')
        if c.getresponse().read()!=Path(__file__).with_name('app.js').read_bytes():
            raise ValueError('请检查 18785 端口对应的 Astra 版本')
        c.request('GET','/api/v1/status')
        if c.getresponse().status!=401:
            raise ValueError('拒绝转发未要求认证的服务')
    finally:
        c.close()
    if '--check' in sys.argv:
        print('私网 HTTPS 启动条件检查通过')
        return 0
    print('签发证书会将设备完整域名写入公开证书透明度日志。Ctrl+C 停止本次转发。')
    if input('同意并启动只读 HTTPS 时输入 YES > ').strip()!='YES':
        return 1
    return subprocess.call(['tailscale','serve','--https=8443','http://127.0.0.1:18785'])


if __name__=='__main__':
    try:
        sys.exit(main())
    except (OSError,ValueError,subprocess.SubprocessError,http.client.HTTPException) as exc:
        print('请检查 Tailscale 与 11 号移动入口。',type(exc).__name__)
        sys.exit(1)
