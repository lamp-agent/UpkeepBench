"""Execute one upstream module probe per disposable, disconnected Linux worker."""

from __future__ import annotations

import subprocess
import uuid
from base64 import b64encode
from hashlib import sha256

from ..lab.execute import IMAGE
from ..lab.guest import canonical, parse
from .catalog import Incident, valid_path, validate_observation

IMAGES = {
    "python": IMAGE,
    "node": "node@sha256:0b019592717d952c939500c73f855a8441f7b6d0b9ad4b4cdcaf086c7de477c4",
}
PYTHON = """
import base64, json, os, subprocess, sys
from pathlib import Path
p=json.load(sys.stdin)
for key, encoded in p["sources"].items():
    target=Path("/tmp/src",key)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(base64.b64decode(encoded,validate=True))
for name in ("work","home"):
    Path("/tmp",name).mkdir()
Path("/tmp/probe.py").write_text(p["probe"],encoding="utf8")
entry="import sys,runpy;sys.path.insert(0,'/tmp/src');runpy.run_path('/tmp/probe.py',run_name='__main__')"
cmd=[sys.executable,"-IBS","-X","utf8","-c",entry]
raise SystemExit(subprocess.run(cmd,input=json.dumps(p["input"]).encode(),cwd="/tmp/work").returncode)
"""
NODE = """
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {dirname,join} from 'node:path';
import {spawnSync} from 'node:child_process';
const p=JSON.parse(readFileSync(0,'utf8'));
for(const [file,body] of Object.entries(p.sources)){
 const path=join('/tmp/src',file);
 mkdirSync(dirname(path),{recursive:true});
 writeFileSync(path,Buffer.from(body,'base64'));
}
mkdirSync('/tmp/work');
mkdirSync('/tmp/home');
writeFileSync('/tmp/probe.mjs',p.probe);
writeFileSync('/tmp/register.mjs', String.raw`
import {registerHooks} from 'node:module';
registerHooks({
 resolve(specifier,context,next){
  try {return next(specifier,context);}
  catch(e) {
   if(e.code!=='ERR_MODULE_NOT_FOUND'||!specifier.endsWith('.js')) throw e;
   return next(specifier.slice(0,-3)+'.ts',context);
  }
 }
});
`);
const proc=spawnSync(process.execPath,['--no-warnings','--import','/tmp/register.mjs','/tmp/probe.mjs'],
 {input:JSON.stringify(p.input),cwd:'/tmp/work',stdio:['pipe','inherit','inherit']});
process.exitCode=proc.status??1;
"""
LAUNCH = {
    "python": ["python", "-IBS", "-X", "utf8", "-c", PYTHON],
    "node": ["node", "--input-type=module", "-e", NODE],
}


def worker_spec(language):
    return {
        "image": IMAGES[language],
        "platform": "linux/amd64",
        "launcher": sha256(canonical(command(language, "disposable")).encode()).hexdigest(),
    }


def command(language, name):
    return [
        "docker",
        "run",
        "-i",
        "--rm",
        "--pull=never",
        "--platform",
        "linux/amd64",
        "--name",
        name,
        "--network",
        "none",
        "--user",
        "65534:65534",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--tmpfs",
        "/tmp:rw,nosuid,noexec,nodev,size=96m",
        "--env",
        "HOME=/tmp/home",
        "--env",
        "TZ=UTC",
        "--cpus",
        "1",
        "--pids-limit",
        "48",
        "--memory",
        "384m",
        IMAGES[language],
        *LAUNCH[language],
    ]


class ProbeError(RuntimeError):
    """A started guest could not carry out the experiment on this revision."""


def run(incident: Incident, files: dict[str, bytes], stimulus: dict):
    if set(files) != set(incident.spec["files"]) or not all(map(valid_path, files)):
        raise ValueError("unlisted worker input")
    envelope = {
        "sources": {p: b64encode(b).decode() for p, b in files.items()},
        "input": stimulus,
        "probe": incident.probe,
    }
    name = "upkeep-replay-" + uuid.uuid4().hex
    try:
        proc = subprocess.run(
            command(incident.language, name),
            input=canonical(envelope).encode(),
            capture_output=True,
            timeout=60,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, check=False, timeout=20)
        raise RuntimeError("worker timed out, observation incomplete") from exc
    if proc.returncode:
        error = (
            ProbeError
            if proc.returncode == 1
            and (b"Traceback (most recent call last)" in proc.stderr or b"Node.js v" in proc.stderr)
            else RuntimeError
        )
        raise error(f"{incident.name}: worker failed. " + proc.stderr[-1200:].decode("utf8", "replace"))
    if len(proc.stdout) > 32768:
        raise ValueError("oversize worker reply")
    result = parse(proc.stdout.decode())
    validate_observation(result)
    return result
