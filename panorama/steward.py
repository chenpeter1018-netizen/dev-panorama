"""Parse user-reviewed suggestions. No write API, executable tools or project data in the prompt."""
import json
import re
from .advisor import invoke, claude
from .records import validate
from .store import Store, digest, field, require, resource, Problem, pack


def parse(raw, lang):
    require(type(raw) is str and len(raw) <= 12000, 'ADVISOR_REPLY')
    code = re.fullmatch(r'```(?:json)?\s*(.*?)\s*```',raw.strip(),re.I|re.S)
    try:
        items = json.loads(code[1] if code else raw)
    except (ValueError, RecursionError) as exc:
        raise Problem('ADVISOR_REPLY') from exc
    require(type(items) is list and 1 <= len(items) <= 8, 'ADVISOR_REPLY')
    rows = []
    for item in items:
        require(type(item) is dict, 'ADVISOR_REPLY')
        kind = item.pop('kind',None)
        if kind in ('idea','task'):
            host = field(item,'tool',60,False) if kind=='task' else ''
            require(item.keys() <= ({'title','tool'} if kind=='task' else {'title'}), 'ADVISOR_REPLY')
            title = field(item,'title',400)
            if host:
                title += (' · 建议工具 ' if lang=='zh' else ' · Suggested tool ') + host
            data = {'title':title}
        elif kind=='cost':
            require(item.keys() <= {'title','category','amount','currency','date','vendor'}, 'ADVISOR_REPLY')
            data = validate('costs',dict(vendor='',url='',note='',invoiced='unknown') | item)
        elif kind=='resource':
            require(item.keys()=={'name','url'},'ADVISOR_REPLY')
            data=dict(name=item['name'],kind='link',location=item['url'],env='shared')
            resource(data)
        else:
            raise Problem('ADVISOR_REPLY')
        rows.append(dict(kind=kind, data=data))
    return rows


def suggest(store, body):
    action = body.get('action')
    keys = {'prompt':set(), 'model':{'reviewed','port','model'}, 'claude':{'reviewed','model'}, 'import':{'reviewed','reply'}}
    require(type(action) is str and action in keys and body.keys() ==
            {'project','lang','message','today','action'} | keys[action] and body['lang'] in ('zh','en'), 'BAD_COMMAND')
    Store(store.home,readonly=True).project(body['project'])
    message = field(body,'message',800)
    require(re.fullmatch(r'\d{4}-\d\d-\d\d',field(body,'today',10)), 'INVALID_FIELD')
    prompt = (("你是全景台项目管家。只把用户要求记录的事项整理成草稿，不执行或授权，不添加虚构内容。缺少金额、币种或网址时用一条想法提示补充。"
               if body['lang']=='zh' else "Act as a project steward. Draft only the requested records. Never execute, grant or invent details. Ask for missing amount, currency or URL in an idea.") +
              ' Return ONLY a JSON array of 1-8 objects. Use one of these exact forms. No secrets, query strings or commands. Use today unless specified. Omit tool if the user did not name one. Use one cost per purchase, with a decimal string and a 3-letter currency code. '
              '{"kind":"idea","title":"..."}, {"kind":"task","title":"...","tool":"OpenCode"}, '
              '{"kind":"resource","name":"...","url":"https://example.org"}, '
              '{"kind":"cost","title":"...","category":"...","amount":"10.00","currency":"CNY","date":"YYYY-MM-DD","vendor":"..."}\n'
              +pack(dict(today=body['today'],message=message)))
    marker=digest(pack([body['project'],prompt]))
    if action=='prompt':
        return dict(prompt=prompt,reviewed=marker)
    require(body['reviewed']==marker,'ADVISOR_STALE')
    if action=='model':
        raw=invoke(body['port'],body['model'],prompt)
    elif action=='claude':
        raw=claude(body['model'],prompt)
    else:
        raw=body['reply']
    return {'suggestions':parse(raw,body['lang'])}
