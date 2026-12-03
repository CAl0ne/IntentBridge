import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop_app import Companion

session='99999999-9999-4999-8999-999999999999'
with tempfile.TemporaryDirectory() as temporary:
    folder=Path(temporary)
    def put(suffix,value):(folder/(session+suffix)).write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
    put('.input.json',{'revision':'one','original':'做一个导出功能'})
    board={'inputRevision':'one','draftId':'draft-one','title':'转交流程测试','summary':'导出当前筛选结果',
           'executionPrompt':'目标：导出当前筛选结果。\n约束：保留原有筛选逻辑。\n验收：输出只含筛选后的记录。',
           'question':{'text':'需要什么格式？','why':'确定交付格式'}}
    put('.intake.json',board)
    app=Companion(session,folder);app.withdraw();app.update()
    def refresh():app.after_cancel(app.job);app.poll();app.update()
    assert app.flow.cget('text')=='需求流程 · 正在补问'
    board['question']=None;put('.intake.json',board);refresh()
    assert app.flow.cget('text')=='需求流程 · 整理稿待发送'
    delivery={'draftId':'draft-one','inputRevision':'one','detail':'测试回执','status':'prepared'}
    for status,label in [('prepared','整理稿待发送'),('sent','整理稿已发送'),('received','Codex 已收到整理稿'),('uncertain','发送结果待核对'),('failed','整理稿发送失败')]:
        delivery['status']=status;put('.delivery.json',delivery);refresh()
        assert app.flow.cget('text')=='需求流程 · '+label
    put('.input.json',{'revision':'two','original':'改成导出 Excel'});refresh()
    assert app.flow.cget('text')=='需求流程 · 新要求待整理'
    assert app.copy_button.cget('state')=='disabled'
    (folder/(session+'.delivery.json')).write_text('{broken',encoding='utf-8');refresh()
    assert app.read_error and '读取异常' in app.flow.cget('text')
    app.close()
print('PASS: clarification, prepared/sent/received/error receipts; new-input invalidation; corrupt-state retention')
