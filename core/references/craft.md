# 按症狀選擇工程方法

先重現、量度，再揀做法。向用戶用白話解釋代價及驗收，無需安裝第三方詞庫。

| 症狀 | 區分原因 | 可選做法及驗收 |
|---|---|---|
| 搵唔到入口、太多選項 | 名稱定層級 | Information scent、progressive disclosure，量完成步數 |
| 撳完冇反應 | 回饋延遲定請求慢 | Perceived latency、optimistic UI，測失敗回復，付款不可假成功 |
| 重複提交、局部故障 | 重試定並發 | Idempotency、graceful degradation，斷網重試及回讀 |
| 載入慢 | 量 I/O 次數及首屏 | Batching、cache、lazy loading，核對失效及舊資料 |
| 畫面狀態不一致 | 多個寫入源 | State ownership、separation of concerns，交叉操作再重開 |
| 測試全綠但出錯 | 零執行定漏斷言 | Property、mutation testing，驗證錯版必敗 |
