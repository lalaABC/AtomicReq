# Picsum 占位图规范手册（`https://picsum.photos/`）

## 1. 标准 URL 语法

仅允许使用带**固定 `seed`** 的 HTTPS 地址（确保同一组件每次打开图片一致，不随机跳变）：

```text
https://picsum.photos/seed/{语义英文seed}/{宽}/{高}
```

可选修饰参数（按需附加，勿过度使用）：
- 黑白风格：`?grayscale`
- 轻度背景模糊（适合做文字背板图）：`?blur=2`（范围 `1`–`10`）
- 组合示例：`https://picsum.photos/seed/tea-banner/800/360?blur=2`

> **命名规则**：`seed` 只使用小写英文字母、数字和短横线 `-`（不要放中文或空格），且同页面不同卡片使用不同 `seed`（例如 `sku-earbuds`、`sku-charger`、`sku-oven`、`sku-vacuum`）。

## 2. 推荐场景与尺寸阶梯

| 使用场景 | 推荐请求尺寸 | 展示样式要求 | 示例 |
| :--- | :--- | :--- | :--- |
| **移动端商品缩略图** | `240/240` 或 `300/300` | `width:76px;height:76px;object-fit:cover;border-radius:var(--radius-control)` | `https://picsum.photos/seed/sku-airpro/240/240` |
| **移动端 Banner / 活动横幅** | `750/320` | `width:100%;aspect-ratio:750/320;object-fit:cover;border-radius:var(--radius-card)` | `https://picsum.photos/seed/promo-spring/750/320` |
| **用户 / 员工 / 商家头像** | `120/120` | `width:40px;height:40px;object-fit:cover;border-radius:50%` | `https://picsum.photos/seed/avatar-chen/120/120` |
| **资讯 / 门店 / 巡检实拍封面** | `600/360` | `width:100%;aspect-ratio:5/3;object-fit:cover;border-radius:var(--radius-control)` | `https://picsum.photos/seed/store-chengdu/600/360` |
| **PC 后台商品/证照缩略图** | `160/160` | `width:44px;height:44px;object-fit:cover;border-radius:var(--radius-control)` | `https://picsum.photos/seed/item-milk/160/160` |

## 3. 禁止事项

1. **禁止无 `seed` 的随机图**：不要写 `https://picsum.photos/300/300`（同一页里多张图容易缓存成完全相同的一张图，且刷新会闪烁变图）。
2. **禁止大图小用**：手机端 76px 缩略图不要请求 `1920/1080`，控制在显示尺寸的 `2x–3x`（`200`–`400`px）即可，加载更快。
3. **禁止丢失容器底色与裁剪**：每个 `<img>` 都必须配 `background: var(--surface-2)`（加载前有柔和底色防白闪）、`object-fit: cover` 和 `loading="lazy"`。
4. **禁止混用其他外链图床**：除 `https://picsum.photos/...`（及重定向域 `https://fastly.picsum.photos/...`）外，其他任何 `http://` / `https://` 外链图片都会被安全守卫拦截。
