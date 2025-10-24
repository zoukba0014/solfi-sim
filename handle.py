import pandas as pd
import matplotlib.pyplot as plt
import os
import sys

# 从命令行获取 CSV 文件路径
if len(sys.argv) < 2:
    print("❌ 用法: python plot_sol_price.py <csv文件路径>")
    sys.exit(1)

csv_path = sys.argv[1]


# 输出文件名（与 CSV 同名）
base_name = os.path.splitext(os.path.basename(csv_path))[0]
output_path = f"{base_name}_price_curve_zoomed.png"

# 读取 CSV
df = pd.read_csv(
    csv_path,
    header=None,
    names=["pool_address", "sol_amount", "usdc_amount"],
    index_col=False,
    sep=",",
)


# 计算价格
df["price"] = df["usdc_amount"] / df["sol_amount"]

df["price"] = df["price"]

# 过滤掉极端值（可选）
df = df[df["price"].between(180, 200)]
print("过滤后剩余行数:", len(df))
# 打印看看数据区间
print(df.head())
print(f"价格范围: {df['price'].min()} ~ {df['price'].max()}")

# 绘图
plt.figure(figsize=(12, 7))  # 大图
plt.plot(df["sol_amount"], df["price"], marker="o", markersize=3)
plt.title(f"SOL Price Curve ({base_name})", fontsize=14)
plt.xlabel("SOL Amount")
plt.ylabel("Price (USDC per SOL)")
plt.grid(True)

plt.ylim(191, 193)

# 保存图片
plt.savefig(output_path, dpi=300, bbox_inches="tight")
plt.show()
