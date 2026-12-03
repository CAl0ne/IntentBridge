export const FIELD_NAMES={original:'任务目标 · Task',context:'相关背景 · Context',constraints:'执行约束 · Constraints',acceptance:'验收标准 · Acceptance Criteria',output:'交付形式 · Output Format'};
export const UNKNOWN='暂不确定，需先确认';
export function questions(answers){
  const bug=/报错|失败|异常|bug|error/i.test(answers.original||'');
  return [
    {key:'original',title:'这次，你想让 Codex 帮你完成什么？',why:'先说你希望发生的变化。任务目标清楚，后面的补问才有方向。',example:'例如：保存订单时出现报错，请帮我找到原因并修复。'},
    {key:'context',title:bug?'问题是在什么操作后出现的？':'Codex 需要了解哪些相关背景？',why:bug?'触发步骤和实际现象能缩小排查范围，避免反复猜测原因。':'只补充相关项目、使用对象或参考材料，能减少无关信息干扰。',example:bug?'例如：编辑订单后点击“保存”，出现“保存失败”；新增订单正常。可附相关日志位置。':'例如：这是给团队内部使用的现有网站；参考文件在项目的 docs 目录。'},
    {key:'constraints',title:'这次有哪些必须守住的边界？',why:'把不能改动的行为、数据或范围说清楚，防止修好一个地方，却影响其他功能。',example:'例如：现有审批规则必须保持不变；本次不部署到生产环境。',choice:'暂时没有额外限制'},
    {key:'acceptance',title:'你会怎样判断这次任务已经做好？',why:'用能实际检查的结果代替“做好一点”，Codex 才能据此测试并说明是否完成。',example:bug?'例如：新增和编辑订单都能保存；失败时显示具体原因；提供实际测试结果。':'例如：在应用里能完成完整流程，刷新后信息仍保留，并能看到实际验证结果。'},
    {key:'output',title:'最后，你希望收到什么？',why:'明确交付形式，能避免只得到解释，却没有你需要的文件或可用结果。',example:'例如：可运行的修改、改动说明和实际测试结果。',options:['可用的修改与验证结果','分析结论、依据和不确定性','需求文档与验收标准']}
  ];
}
export function missing(answers){return ['context','constraints','acceptance','output'].filter(k=>!answers[k]?.trim()||answers[k]===UNKNOWN);}
export function compose(answers,strength='MUST'){
  if(!answers.original?.trim())return '';
  const parts=['# Task\n'+answers.original.trim()];
  for(const [key,title] of [['context','Context'],['constraints','Constraints'],['acceptance','Acceptance Criteria'],['output','Output Format']]){
    const value=answers[key]?.trim();
    if(value&&value!==UNKNOWN)parts.push('# '+title+'\n'+(key==='constraints'&&value!=='暂时没有额外限制'?strength+': ':'')+value);
  }
  const gaps=missing(answers);
  if(gaps.length)parts.push('# 待确认\n'+gaps.map(k=>'- '+FIELD_NAMES[k]).join('\n')+'\n先补清会影响执行的缺口，不把未知信息当作事实。');
  parts.push('# 执行与验证\nSHOULD: 先检查与任务直接相关的项目和 AGENTS.md，复杂任务先分析与规划，再执行。\nMUST NOT: 将未经验证的推测或未运行的测试写成事实。\nMUST: 按验收标准报告实际结果；未完成项明确说明。\n默认使用中文，技术标识符、日志、路径和指定文案保留原样。');
  return parts.join('\n\n');
}
export function nextIndex(answers,start=0){const list=questions(answers);for(let i=start;i<list.length;i++)if(!answers[list[i].key]?.trim())return i;return list.length;}
