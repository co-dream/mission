"""Local conversational command registry. Help never imports the task runtime."""
import argparse

HOME="""Mission 幫你將想法變成可以驗收嘅成果。唔使識寫程式，直接講想做到咩。

試下照打
  {m} 幫我整一個活動報名網站
  {m} 比較兩個方案，暫時唔改檔
  {m} 查吓點解同一張單會出兩次，先唔好修

開工前會列明改咩、點驗同用幾多額度。確認最新方案先做，唔肯定可以先叫佢改方案。
{m} status 睇進度　{m} pause 暫停　{m} resume 繼續　{m} stop 停止
想了解更多，打 {m} help topics。"""

# topic -> explanation and supported conversation requests
PAGES={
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


def render(host,topic):
    m='$mission' if host=='codex' else '/mission'
    if topic=='home':
        return HOME.format(m=m)
    if topic=='topics':
        return '\n'.join(m+' help '+k+'　'+v[0].split('。')[0] for k,v in PAGES.items())
    if topic=='commands':
        return '\n'.join(k+'　'+v[1] for k,v in PAGES.items() if v[1])
    return PAGES[topic][0]


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('host',choices=('cc','codex','gemini'))
    p.add_argument('topic',nargs='?',default='home',choices=['home','topics','commands',*PAGES])
    args=p.parse_args()
    print(render(args.host,args.topic))
