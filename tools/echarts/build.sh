#!/usr/bin/env bash
# 重新生成精简版 ECharts（仅折线图、柱状图、坐标轴、提示框、图例，Canvas 渲染）
set -euo pipefail
cd "$(dirname "$0")"
npm init -y >/dev/null
npm i --no-save echarts@6.1.0 esbuild@0.24.0
npx esbuild entry.js --bundle --minify --format=iife --legal-comments=eof --outfile=../../docs/vendor/echarts.lite.min.js
