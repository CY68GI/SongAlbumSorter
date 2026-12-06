# Spec Delta

## RENAMED Requirements

- FROM: ### Requirement: 大结果分批渲染且插入期间保持可响应
- TO: ### Requirement: 大结果通过模型-视图懒加载且保持可响应

## MODIFIED Requirements

### Requirement: 大结果通过模型-视图懒加载且保持可响应

当一次扫描的结果包含大量行时，系统 SHALL 通过模型-视图架构只绘制可见行，MUST NOT 在一次事件回调内插入并绘制全部行。加载与滚动期间窗口 SHALL 能继续响应重绘与输入。

#### Scenario: 一千行结果

- **WHEN** 扫描出 1000 个候选文件
- **THEN** 表格只绘制可见行，加载与滚动期间窗口不进入"未响应"状态，填完后统计数字与行数一致

#### Scenario: 少量结果不分批

- **WHEN** 扫描出 50 个候选文件
- **THEN** 表格正常显示全部行，没有可察觉的渐进填充
