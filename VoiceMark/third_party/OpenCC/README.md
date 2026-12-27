# OpenCC 繁简字符表

`TSCharacters.txt`、`LICENSE` 原样取自 [BYVoid/OpenCC ver.1.1.9](https://github.com/BYVoid/OpenCC/tree/ver.1.1.9)。[原始字符表](https://github.com/BYVoid/OpenCC/blob/ver.1.1.9/data/dictionary/TSCharacters.txt) 的 Git blob 标识为 `a236514576eed080868c64b4899c46315063ce02`，协议见 [LICENSE](LICENSE)。

普通话主指标保留繁简差异。附加统计 `folded_cer` 对参考及识别文本逐字取该表第一候选，再按同一套字错率算法计算。不做短语消歧和读音转换。此项用于评估书写系统差异的影响，无法涵盖完整的繁简转换。
