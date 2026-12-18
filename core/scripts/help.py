"""Local conversational command registry. Help never imports the task runtime."""
import argparse

HOME_EN="""Mission turns your request into verifiable results. Describe the goal in plain words; no coding required.

Try asking
  {m} Build an event registration page
  {m} Compare two approaches without editing files yet
  {m} Find why an order was created twice; diagnose only, do not fix yet

Before starting, Mission lists what will change, how it will be checked, and the quota impact. Work starts only after you confirm the latest plan.
{m} status progress · {m} pause save · {m} resume continue · {m} stop end
For more, enter {m} help topics."""

HOME_HK="""Mission 幫你將想法變成可以驗收嘅成果。唔使識寫程式，直接講想做到咩。

試下照打
  {m} 幫我整一個活動報名網站
  {m} 比較兩個方案，暫時唔改檔
  {m} 查吓點解同一張單會出兩次，先唔好修

開工前會列明改咩、點驗同用幾多額度。確認最新方案先做，唔肯定可以先叫佢改方案。
{m} status 睇進度　{m} pause 暫停　{m} resume 繼續　{m} stop 停止
想了解更多，打 {m} help topics。"""

HOME_CN="""Mission 帮你将想法变成可以验收的成果。不用懂写程序，直接说想做到什么。

试下照打
  {m} 帮我做一个活动报名网站
  {m} 比较两个方案，暂时不改文件
  {m} 查下为什么同一张单会出两次，先不要修

开工前会列明改什么、怎么验和用多少额度。确认最新方案才做，不确定可以先让它改方案。
{m} status 看进度　{m} pause 暂停　{m} resume 继续　{m} stop 停止
想了解更多，输入 {m} help topics。"""

# topic -> explanation and supported conversation requests
PAGES={
'start':('State the desired outcome, what must stay unchanged, and one passing example. Add "plan only, do not edit yet" to preview the plan first.','plan'),
'modes':('Use lite for small reversible edits, full for cross-module work, research to verify facts, strategy to compare options, and investigate to find root causes. Or just describe your goal.','lite full research strategy investigate investigation'),
'progress':('Use status to inspect progress and audit to verify evidence. Use pause to save state, resume to continue after checks, and stop to end the task (existing edits stay in place).','status audit pause resume stop'),
'models':('Use models to list eligible workers for this turn. Smart (default) stays on the current platform; Single uses the current model; Manual pins one worker; Hybrid needs per-task approval and a working bridge.','models hybrid on|hybrid off'),
'review':('Use review for read-only inspection. To reduce bias, ask a different model family to lock a first draft on anonymized output before seeing test results, plus an independent counterexample test for blind or R3 tasks. Checks record passed, skipped, and failed separately; missing prerequisites or failed checks stop closure until resolved.','review'),
'evolve':('Ask Mission to check what can be simplified: audit inventories files, simplify spots duplication, and compare diffs against an older baseline. Read-only proposals only; new models are never auto-enabled.','evolve'),
'cost':('Receipts default to off; choose on-demand to estimate on request or detailed to show on completion. Quota checks still run. Pass a task directory to cost for saved receipts, use cost-status for price dates, and run cost-update to refresh prices online; estimates and actual charges stay separate.','cost cost-status cost-update'),
'learning':('Records verified lessons and counterexamples locally, surfacing up to three relevant cards per task within approved scope without rewriting core rules.','learning'),
'recovery':('Use status to inspect where work stopped, roles, and agent IDs. A Codex errored event indicates an error, not verified exit; keep saved evidence and pause or stop (that seat cannot resume or deliver in the same round, and automatic replacement is unsupported). Do not rerun an already-started test in the same round, verify exit and quota before replacing a reviewer, and inspect the owning process before touching a stale index.lock.',''),
'privacy':('Pass a task directory to learning to inspect local lessons. Cross-platform sharing defaults to off; never send secrets, credentials, or full raw transcripts to another provider.','learning'),
'settings':('Use config to view settings (changes always ask first). Use doctor to check installation, setup to configure a platform, update Mission to upgrade, and uninstall to remove.','config setup doctor update Mission|uninstall'),
'pstack':('When upstream changes, auto allows built-in fallbacks, strict stops on incompatibility, and builtin uses built-in steps only. Tasks that explicitly require upstream pstack stop until compatible.',''),
'advanced':('Use benchmark to lock the task, scoring, isolation, models, and budget before deciding whether to run. Chat requests and CLI tools are separate; pass --help to scripts for CLI flags.','benchmark'),
'faq':('PASS means the checked scope passed; FAIL means a requirement was missed; BLOCKED means a prerequisite is missing; NEEDS DECISION waits for your choice. If a run is interrupted, check status first instead of rerunning in the same round; tasks are not guaranteed to continue across machine shutdown.','')
}

PAGES_HK={
'start':('講想要嘅結果、唔改得嘅地方同一個成功例子。只想睇計劃就加「先唔好做」。','plan'),
'modes':('小改用 lite，跨功能用 full，查資料用 research，揀方案用 strategy，追原因用 investigate。唔識揀就直接講目標。','lite full research strategy investigate investigation'),
'progress':('status 睇做咗幾多。audit 對證據。pause 留低進度，resume 核對後繼續。stop 終止，已做嘅更改要另行還原。','status audit pause resume stop'),
'models':('models 睇今次真係可以派畀邊個。預設 Smart 限同平台。Single 自己做，Manual 指定人選，Hybrid 另需今次批准及可用通道。','models hybrid on|hybrid off'),
'review':('review 只搵問題。想減少偏見，可以要求另一個模型獨立試用，先交第一份判斷，再睇原先結果。盲審或高風險 R3 再用獨立測試搵反例，未通過唔會結案。passed 係通過，skipped 係跳過，failed 係失敗。欠反證就先跑已批准嘅測試，失敗就查收據再決定返修或停止。資料或權限不足會停。','review'),
'evolve':('要求「檢查 Mission 有咩可以簡化」。audit 盤點，simplify 搵重複，compare 對照舊版。只交建議，保留原版同驗收要求。新模型唔會自動啟用。','evolve'),
'cost':('預設 off 唔建成本收據，on-demand 查先估，detailed 做完即估。額度照核。cost 加任務目錄查舊收據。cost-status 睇價目日期。cost-update 先會上網更新。估算同實扣分開，查唔到就寫未知。','cost cost-status cost-update'),
'learning':('記低已驗證嘅做法同反例，每次最多提示三張相關卡。只限已批範圍，唔會自動改規則。','learning'),
'recovery':('用 status 睇中斷位置、角色同 Agent ID。Codex 出現 errored 代表工作出錯，未證明已退出。已存證據會保留，請用 pause 暫停或 stop 停止。該席今輪唔可以恢復或交付，亦不支援自動替補。測試已開始就唔可同輪再跑。換覆核員要核實退出同餘額，之後再有活動就停。舊 index.lock 要先查原程序，唔好直接刪。',''),
'privacy':('learning 加任務目錄睇建議。預設唔跨平台分享。私密資料、登入資料同完整對話唔可以交畀其他模型。','learning'),
'settings':('config 睇設定。改設定會先問。doctor 檢查安裝，setup 安裝，update Mission 更新，uninstall 移除。','config setup doctor update Mission|uninstall'),
'pstack':('上游大改時 auto 可以用內置流程，strict 會停低，builtin 只用內置流程。指定必須用上游嘅工作會等相容先做。',''),
'advanced':('benchmark 先定同一條題目、評分同額度，再決定跑唔跑。命令列同對話分開，程式用 --help 睇參數。','benchmark'),
'faq':('PASS 代表指定範圍驗收通過。FAIL 代表未達標。BLOCKED 代表缺必要條件。NEEDS DECISION 代表等你決定。測試中斷先查進度，唔可以同輪再跑。關機後唔保證繼續。','')
}

PAGES_CN={
'start':('说想要的结果、不能改的地方和一个成功例子。只想看计划就加“先不要做”。','plan'),
'modes':('小改用 lite，跨功能用 full，查资料用 research，选方案用 strategy，追原因用 investigate。不会选就直接说目标。','lite full research strategy investigate investigation'),
'progress':('status 看做了多少。audit 核对证据。pause 保存进度，resume 核对后继续。stop 终止，已做的修改需另行还原。','status audit pause resume stop'),
'models':('models 看本次真正可派给谁。默认 Smart 限同平台。Single 自己做，Manual 指定人选，Hybrid 另需本次批准及可用通道。','models hybrid on|hybrid off'),
'review':('review 只找问题。想减少偏见，可要求另一模型家族独立试用，先交首份判断，再看原结果。盲审或高风险 R3 再用独立测试找反例，未通过不结案。passed 是通过，skipped 是跳过，failed 是失败。缺反证先跑已批准测试，失败查收据再决定返修或停止。资料或权限不足会停。','review'),
'evolve':('要求“检查 Mission 有什么可以简化”。audit 盘点，simplify 找重复，compare 对照旧版。只交建议，保留原版与验收要求。新模型不会自动启用。','evolve'),
'cost':('默认 off 不建成本收据，on-demand 查询时估算，detailed 完成后估算。额度照核。cost 加任务目录查旧收据。cost-status 看价目日期。cost-update 才会联网更新。估算与实扣分开，查不到写未知。','cost cost-status cost-update'),
'learning':('记录已验证的做法和反例，每次最多提示三张相关卡。只限已批范围，不会自动改规则。','learning'),
'recovery':('用 status 看中断位置、角色和 Agent ID。Codex 出现 errored 代表工作出错，未证明已退出。已存证据会保留，请用 pause 暂停或 stop 停止。该席本轮不可恢复或交付，亦不支持自动替补。测试已开始就不可同轮重跑。换复核员需核实退出和余额，之后再有活动即停。旧 index.lock 先查原进程，不要直接删。',''),
'privacy':('learning 加任务目录看建议。默认不跨平台分享。私密资料、登录凭据与完整对话不可交给其他模型。','learning'),
'settings':('config 看设置。改设置会先问。doctor 检查安装，setup 安装，update Mission 更新，uninstall 卸载。','config setup doctor update Mission|uninstall'),
'pstack':('上游大改时 auto 可用内置流程，strict 会停下，builtin 只用内置流程。指定必须用上游的工作会等兼容才做。',''),
'advanced':('benchmark 先定同一题目、评分和额度，再决定跑不跑。命令行与对话分开，脚本用 --help 看参数。','benchmark'),
'faq':('PASS 代表指定范围验收通过。FAIL 代表未达标。BLOCKED 代表缺必要条件。NEEDS DECISION 代表等你决定。测试中断先查进度，不可同轮重跑。关机后不保证继续。','')
}

HOME=HOME_EN
BUNDLES={'en':(HOME_EN,PAGES),'zh-hk':(HOME_HK,PAGES_HK),'zh-cn':(HOME_CN,PAGES_CN)}


def render(host,topic='home',lang='en'):
    m='$mission' if host=='codex' else '/mission'
    home,pages=BUNDLES[lang]
    if topic=='home':
        return home.format(m=m)
    if topic=='topics':
        sep='  ' if lang=='en' else '　'
        return '\n'.join(m+' help '+k+sep+v[0].split('。')[0].split('. ')[0].rstrip('.') for k,v in pages.items())
    if topic=='commands':
        sep='  ' if lang=='en' else '　'
        return '\n'.join(k+sep+v[1] for k,v in pages.items() if v[1])
    return pages[topic][0]


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('host',choices=('cc','codex','gemini'))
    p.add_argument('topic',nargs='?',default='home',choices=['home','topics','commands',*PAGES])
    p.add_argument('--lang',default='en',choices=('en','zh-hk','zh-cn'))
    args=p.parse_args()
    print(render(args.host,args.topic,args.lang))
