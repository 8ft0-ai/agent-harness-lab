"""No live transport. The model response is deterministic."""
import json,os,pty,select,subprocess,termios,time
from pathlib import Path
import inference_mcp as mcp
import nvidia_build_bridge as bridge
from direct import V2_SCHEMA, classify, preserve_schema

model=mcp.MODEL
assert not Path('/relay.sock').exists() and not Path('/data').exists()
assert not list(Path('/state').iterdir())
# Codex rust-v0.177.3 memories/write/src/phase1_output.rs, v2.
schema=V2_SCHEMA
payload={'model':model,'input':[{'role':'user','content':'Return the lesson.'}],
         'text':{'format':{'name':'memory','type':'json_schema','strict':True,'schema':schema}}}
translated=bridge.responses_to_chat_request(payload)
without=bridge.responses_to_chat_request({k:v for k,v in payload.items() if k!='text'})
print('Unmodified bridge preserved the schema:',translated!=without,flush=True)
mcp.validate_request(dict(request_id='control',model=model,messages=translated['messages'],
                          tools=[],max_output_tokens=4096,stream=False,retries=0,paid_fallback=False))
print('synthetic tool-free control accepted by local validator')

preserve_schema(bridge)
assert bridge.responses_to_chat_request({k:v for k,v in payload.items() if k!='text'}) == without
corrected = bridge.responses_to_chat_request(payload)
assert corrected['response_format'] == {
    'type':'json_schema', 'json_schema':{'name':'memory','strict':True,'schema':schema}}
for invalid in ({'strict':False}, {'schema':{}}, {'name':''}):
    bad = dict(payload,text={'format':{**payload['text']['format'],**invalid}})
    try:
        bridge.responses_to_chat_request(bad)
    except bridge.BridgePayloadError:
        continue
    raise AssertionError('unsafe schema accepted')

reports=[]
continued=[]
structured=[]
answer={'rollout_summary':'synthetic marker', 'rollout_slug':'offline'}

def diagnostic_cases():
    message = {'role':'assistant', 'content':json.dumps(answer)}
    choice = {'finish_reason':'stop', 'message':message}
    valid = {'model':model, 'choices':[choice]}
    def content(text):
        return dict(valid, choices=[dict(choice, message=dict(message, content=text))])

    cases = {
        'valid': valid,
        'model_identity': dict(valid, model='unexpected'),
        'choice_envelope': dict(valid, choices=[]),
        'finish_reason': dict(valid, choices=[dict(choice, finish_reason='length')]),
        'bridge_envelope': content(42),
        'unexpected_output': content(''),
        'json_decode': content('invalid'),
        'v2_fields': content('{}'),
    }
    for expected, response in cases.items():
        assert classify(bridge, response, model, mcp.REPORTED_ALIAS) == expected
    print('8 synthetic response classifications passed', flush=True)


diagnostic_cases()


def chat(endpoint,body):
    data=json.loads(body)
    assert data['model']==model
    if 'response_format' in data:
        fmt=data['response_format']
        assert fmt['type']=='json_schema'
        metadata=fmt['json_schema']
        assert metadata['schema']==schema and metadata['strict'] is True
        structured.append(True)
        return json.dumps(dict(id='chatcmpl-schema',object='chat.completion',model=model,
            choices=[dict(index=0,finish_reason='stop',message=dict(role='assistant',content=json.dumps(answer)))],
            usage=dict(prompt_tokens=1,completion_tokens=1,total_tokens=2))).encode()
    tools=data.get('tools',[])
    names=[t['function']['name'] for t in tools]
    req=dict(request_id='lab16',model=data['model'],messages=data['messages'],tools=tools,
             max_output_tokens=4096,stream=False,retries=0,paid_fallback=False)
    result='accepted'
    try: mcp.validate_request(req)
    except mcp.Reject as exc: result=str(exc)
    foreground=any('Reply with the test marker only.' in str(msg.get('content')) for msg in data['messages'])
    consolidation=any('Consolidate the supplied rollout summaries' in str(msg.get('content')) for msg in data['messages'])
    kind='foreground' if foreground else ('consolidation' if consolidation else 'unknown')
    print(kind,'translated bytes',len(body),'tools',len(names),'outside allowlist',len(set(names)-mcp.ALLOWLIST_TOOLS),
          'MCP validation',result,flush=True)
    if foreground and not any(k=='foreground' for k,_ in reports):
        assert 'exec_command' in names
        reports.append((kind,result))
        arguments=json.dumps({'cmd':'printf LAB16_SYNTHETIC_TOOL'})
        call={'id':'call_read_marker','type':'function',
              'function':{'name':'exec_command','arguments':arguments}}
        return json.dumps(dict(id='chatcmpl-tool',object='chat.completion',model=model,
            choices=[dict(index=0,finish_reason='tool_calls',
                          message=dict(role='assistant',content=None,tool_calls=[call]))],
            usage=dict(prompt_tokens=1,completion_tokens=1,total_tokens=2))).encode()
    if foreground:
        continued.append(any(msg.get('role')=='tool' and msg.get('tool_call_id')=='call_read_marker'
                             and 'LAB16_SYNTHETIC_TOOL' in str(msg.get('content'))
                             for msg in data['messages']))
    reports.append((kind,result))
    return json.dumps(dict(id='chatcmpl-test',object='chat.completion',model=model,
           choices=[dict(index=0,finish_reason='stop',message=dict(role='assistant',content='LAB16_OK' if foreground else 'STARTUP_OK'))],
           usage=dict(prompt_tokens=1,completion_tokens=1,total_tokens=2))).encode()

b=bridge.start_in_process_bridge(api_key='test-local-relay',build_base_url='http://127.0.0.1:8017/v1',
    log_path=Path('/tmp/bridge.log'),request_transport=chat,allowed_model=model)
os.environ['CODEX_BRIDGE_TOKEN']=b.client_token
Path('/state/config.toml').write_text(f"""
model_provider="benchmark"
model="{model}"
web_search="disabled"
approval_policy="never"
check_for_update_on_startup=false
[features]
memories=true
[projects."/work/control"]
trust_level="trusted"
[memories]
version="v2"
min_rate_limit_remaining_percent=25
extract_model="{model}"
consolidation_model="{model}"
[model_providers.benchmark]
name="Benchmark"
base_url="{b.origin}/v1"
env_key="CODEX_BRIDGE_TOKEN"
wire_api="responses"
request_max_retries=0
stream_max_retries=0
""")
# Exercise the actual Responses wire format without producing a learning thread.
Path('/tmp/schema.json').write_text(json.dumps(schema))
result=subprocess.run(['codex','exec','--ephemeral','--skip-git-repo-check',
                       '--output-schema','/tmp/schema.json','Return the synthetic summary.'],
                      capture_output=True,timeout=15)
assert result.returncode==0 and structured==[True], (result.returncode,len(structured))
assert json.loads(result.stdout)==answer
print('strict v2 schema and scripted JSON round trip OK',flush=True)
master,slave=pty.openpty()
termios.tcsetwinsize(slave,(40,120))
cmd=['codex','--no-daemon','--no-alt-screen','--strict-config','Reply with the test marker only.']
with subprocess.Popen(cmd,stdin=slave,stdout=slave,stderr=slave) as p:
    screen=b''
    try:
        until=time.monotonic()+16
        while p.poll() is None and time.monotonic()<until:
            if select.select([master],[],[],0.2)[0]:
                data=os.read(master,65536)
                screen+=data
                if b'\x1b[6n' in data: os.write(master,b'\x1b[1;1R')
            if b'LAB16_OK' in screen and len(reports)>=2: break
        print('tool continuation',continued==[True])
        assert continued==[True]
        print('interactive scripted reply', b'LAB16_OK' in screen, 'requests',len(reports))
        if b'LAB16_OK' not in screen or {k for k,_ in reports}!={'foreground','consolidation'}:
            raise SystemExit(1)
    finally:
        p.terminate()
        os.close(master)
        os.close(slave)
        b.close()
