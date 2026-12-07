#!/bin/zsh
cd -- "${0:A:h}" || exit 1
open 'https://www.pushplus.plus/'
./.venv/bin/python wechat_digest.py --bind
read -k 1 '?按任意键关闭窗口。'
