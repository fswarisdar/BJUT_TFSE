# 项目工程文档导航

本套文档覆盖整个G3馆际互借系统。正文使用英文，成员使用A/B/C代号。文档按需求、设计、质量验证和项目管理组织，代码与测试通过需求编号建立对应关系。

## 阅读顺序

| 文件 | 内容 |
|---|---|
| [vision.md](vision.md) | 产品目标、范围、成功指标 |
| [process.md](process.md) | 过程选择、团队职责、Scrum映射 |
| [srs.md](srs.md) | 功能与非功能需求、用户画像、用户故事 |
| [requirements-model.md](requirements-model.md) | 职责、状态图、数据关系 |
| [design.md](design.md) | 模块边界、校验、接口与事务 |
| [architecture.md](architecture.md) | 架构、质量属性与取舍 |
| [security-privacy.md](security-privacy.md) | 威胁、权限矩阵、隐私管理 |
| [qa-reviews.md](qa-reviews.md) | 问题、整改、验证与评审流程 |
| [test-design.md](test-design.md) | 测试策略、等价类、验收对应 |
| [formal.md](formal.md) | 禁止重复发运的模型与安全论证 |
| [metrics-estimate.md](metrics-estimate.md) | 代码与性能度量、COCOMO估算、DevOps指标 |
| [rmmm-ethics.md](rmmm-ethics.md) | 风险登记、EVA场景、伦理责任 |
| [devops.md](devops.md) | 分支、CI、运行、备份、发布 |
| [manual-acceptance.md](manual-acceptance.md) | 整体网页验收步骤与证据采集 |
| [submission-checklist.md](submission-checklist.md) | 最终要求核对与发布待办 |
| [ai-declaration.md](ai-declaration.md) | AI协助、代码来源和复核职责 |
| [evidence/verification.md](evidence/verification.md) | 测试环境、结果、性能与启动验证 |

Markdown状态图和架构图采用Mermaid，上传GitHub后可直接查看。它们使用当前项目中的真实状态与组件名称。

## 验证数据

自动化测试37项通过，Ruff检查通过。1000条书目及复本、40次HTTP检索的p95为50.747毫秒，满足2秒目标。测试、原始度量结果和参数均保存在 `evidence/`。

个人作业、周报、最终报告及汇报材料分别归档到 `assignments/`、`weekly-reports/`、`report/` 和 `presentation/`。最终发布待办统一在提交清单维护。

## 课程依据

- [ProjectSpec](https://github.com/fswarisdar/BJUT_TFSE/blob/main/ProjectTemplate/ProjectSpec.md)
- [G3选题](https://github.com/fswarisdar/BJUT_TFSE/blob/main/ProjectTemplate/ProjectIdeas_Groups.md)
- [LectureProjectAlignment](https://github.com/fswarisdar/BJUT_TFSE/blob/main/ProjectTemplate/LectureProjectAlignment.md)

编号约定：M1至M10对应教师项目规范；F01至F17对应团队功能；T01至T10对应团队验收用例。
