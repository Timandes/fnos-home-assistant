# 项目约束

## ChangeLog 与发布说明

- 新增、改写或归档 `CHANGELOG.md` 条目时，必须对照历史条目的格式，
  核对变更对应的 PR、Issue 和贡献者；不得仅将 `Unreleased` 原文移入版本章节
  就视为完成发布说明审阅。
- 有对应 PR 的条目必须附上可点击的 PR 编号及链接；相关 Issue 可同时关联，
  但不能替代 PR 关联。没有对应 PR 的变更不强行添加，也不得编造关联。
- 对其他贡献者提供的变更，必须核实实际贡献者的 GitHub 用户名，
  在相关条目中附上感谢文字和个人主页链接；不得将合并者自动视为贡献者。
  格式示例：`（[#9](https://github.com/Timandes/fnos-home-assistant/pull/9)，
  感谢 [@username](https://github.com/username)）`。
- 改写条目时必须保留已有且仍然正确的 PR、Issue 关联和贡献致谢。
- 创建或更新 GitHub Release 时，必须同步对应版本的 ChangeLog 内容，
  并再次检查 PR 关联和贡献致谢没有遗漏。

## 提交前验证

- 执行任何 `git commit` 前，必须读取 `.github/workflows/validate.yaml` 中
  `validate-lint` job 的当前定义，并在本地执行其全部等效步骤。
- 只有 `validate-lint` 的全部等效步骤均成功后，才允许创建提交。
- 任一步骤无法执行或返回失败时，必须先修复问题并重新验证；禁止跳过或绕过验证。
