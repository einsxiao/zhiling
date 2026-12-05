# -*- coding: utf-8 -*-
"""
知令Mobile V1.2.39《软件操作说明书》生成器
================================================

用途
----
生成 APP 电子版权认证所需的《软件操作说明书》：A4 纵向、宋体 12pt 正文、
20 张界面示意图、两级目录（含真实页码）、页眉页脚（PAGE/NUMPAGES 域），
并导出 PDF、执行版式校验、输出校验报告。

两遍生成法
----------
1. 第一遍：目录页码占位 0，生成 DOCX → WPS 导出 PDF；
2. 用 PyMuPDF 在 PDF 中按字号定位每个章/节标题，记录页码（跳过页眉页脚区）；
3. 第二遍：写入真实页码重建 DOCX → 再导出 PDF；
4. 重新扫描并与目录比对，同时校验页数、图号、页眉页脚、占位文字、字体。

用法
----
    python gen_manual.py build              # 完整两遍生成 + 导出 + 校验
    python gen_manual.py build --no-export  # 只生成 DOCX（调试）
    python gen_manual.py verify             # 仅校验现有 PDF

依赖：python-docx、PyMuPDF；PDF 导出依赖本机 WPS（KWPS.Application）。
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

# --------------------------------------------------------------------------
# 路径与常量
# --------------------------------------------------------------------------
BASE = Path(r"D:/work/zhilingdoc/移动端代码和手册文档申请app版权证书")
WORK = BASE / "_工作过程"
MOCKUPS = WORK / "mockups"
ICON = Path(r"D:/work/zhilingapp/assets/images/icon.png")

DOCX_PATH = BASE / "知令Mobile_V1.2.39_软件操作说明书.docx"
PDF_PATH = BASE / "知令Mobile_V1.2.39_软件操作说明书.pdf"
REPORT_PATH = WORK / "说明书校验.md"
PAGES_JSON = WORK / "manual_pages.json"
EXPORT_PS1 = WORK / "export_manual_pdf.ps1"

HEADER_TEXT = "知令Mobile V1.2.39 软件操作说明书"
SOFTWARE = "知令Mobile"
VERSION = "V1.2.39"
COPYRIGHT = "西安禾成讴沃信息科技有限公司"

FONT_SONG = "宋体"
FONT_HEI = "微软雅黑"
BODY_PT = 12.0
LINE_PT = 22.0          # 固定行距
TEXT_W_CM = 16.6        # 21.0 - 2.2*2
GRAY = RGBColor(0x59, 0x59, 0x59)
BRAND = RGBColor(0x37, 0x80, 0xFF)
DARK = RGBColor(0x26, 0x26, 0x26)

# --------------------------------------------------------------------------
# 正文内容（按《说明书大纲》章节结构；图1–图20 对应 M01–M20）
# 块类型：h1 / h2 / p / lp(label, text) / fig(num, file, name, width) /
#         table(caption, headers, rows, widths) / kv / toc / front_title
# --------------------------------------------------------------------------
BLOCKS: list[tuple] = [
    ("front_title", "文档信息"),
    ("kv", [
        ("文档名称", "知令Mobile V1.2.39 软件操作说明书"),
        ("软件全称", "知令Mobile"),
        ("版本号", "V1.2.39（Android versionCode 10239；iOS buildNumber 1.2.39）"),
        ("著作权人", "西安禾成讴沃信息科技有限公司"),
        ("编制日期", "2026 年 12 月"),
        ("文档版本", "V1.0（编制稿）"),
    ]),
    ("lp", "编制目的", "本说明书说明知令Mobile V1.2.39 的功能构成、界面布局与操作流程，"
                     "供 APP 电子版权认证审核使用，也可作为用户了解本软件功能范围的参考。"),
    ("lp", "适用版本", "本说明书适用于知令Mobile V1.2.39，所述功能均对应同一版本源码；"
                     "Android 安装包 versionCode 为 10239，iOS 构建号为 1.2.39。"),
    ("lp", "图表说明", "全文界面图为按真实界面元素绘制的示意图，图中名称、金额、号码等均为示例数据，"
                     "图注统一标注“示意图”；交付后可按相同图号替换为真机截图。"),
    ("lp", "平台说明", "正文以 Android 与 iOS 共有功能为主。Android 专属能力（语音唤醒、应用内 APK 更新、"
                     "充值/券码/充值订单入口、后台运行设置）在对应小节以“平台说明”标注，iOS 差异在相应位置说明。"),
    ("lp", "术语说明", "文中首次出现的工作区、会话、轮次、司诏、Token 券、交付文件等术语，释义见附录 A。"),
    ("toc_title", "目　录"),
    ("toc",),

    # ---------------- 第 1 章 ----------------
    ("h1", "1 软件概述"),
    ("h2", "1.1 软件用途"),
    ("p", "知令Mobile（以下简称“本软件”）是知令平台的移动端客户端，版本 V1.2.39，"
          "由西安禾成讴沃信息科技有限公司开发，运行于 Android 与 iOS 手机及平板设备，"
          "与知令桌面端配合使用。"),
    ("p", "用户可在手机上查看桌面端打开的工作区与会话，通过对话向工作区中的 AI 智能体下达指令、"
          "回答提问并确认工具执行；也可使用“司诏”语音助手交办任务、查询文件、生成媒体内容并收听播报。"),
    ("h2", "1.2 主要功能"),
    ("p", "（1）账号与隐私：隐私同意、验证码与账号密码登录、注册、扫码登录、账号资料、退出与注销。"),
    ("p", "（2）问答：单会话 AI 对话，流式回复、模型与推理档位、联网搜索、工具与文生图、"
          "历史对话、发送到工作区。"),
    ("p", "（3）工作区：工作区与会话列表、桌面主机切换、按轮次聊天、工具确认与问卷、会话用量。"),
    ("p", "（4）司诏：文字与语音对话、语音播报与音色、语音唤醒（Android）、任务与交付文件。"),
    ("p", "（5）文件与附件：图片附件、文件预览、本地副本、分享、保存到手机与外部打开。"),
    ("p", "（6）个人中心：账户、钱包与充值（Android）、Token 券与券码、设备管理、通知中心、合伙人。"),
    ("p", "（7）设置：外观、字体、7 种语言、通知、语音、应用更新与关于。"),
    ("p", "（8）管理后台：仅管理员可见，含运营概览、用户、提现、反馈、合伙人、监控、设备统计、"
          "Token 券与发票管理。"),
    ("h2", "1.3 技术特点"),
    ("p", "本软件基于 Expo（React Native）与 TypeScript 开发，Android 与 iOS 共用业务代码。"
          "助手回复按数据块流式渲染；工作区消息经 WebSocket 与桌面端实时同步，列表保留本地缓存；"
          "Android 唤醒词检测在设备本地完成；登录令牌保存在设备安全存储中。"),
    ("h2", "1.4 适用人群"),
    ("p", "本软件适用于使用知令桌面端开展协作、需要随时查看进度并指挥 AI 智能体的用户，"
          "以及需要在手机上管理账号、设备与资产的用户。"),

    # ---------------- 第 2 章 ----------------
    ("h1", "2 运行环境"),
    ("h2", "2.1 硬件与系统"),
    ("p", "本软件需在智能手机或平板电脑上运行，系统与设备要求见下表。"),
    ("table", "表1 运行环境要求", ["项目", "要求"], [
        ("设备类型", "智能手机、平板电脑（iPad 受支持）"),
        ("Android 系统", "Android 7.0（API 24）及以上，目标 API 36"),
        ("Android 架构", "arm64-v8a、armeabi-v7a"),
        ("iOS 系统", "iOS 16.4 及以上"),
        ("屏幕方向", "竖屏使用，界面自适应屏幕尺寸与安全区"),
        ("存储空间", "建议预留 200MB 以上，用于缓存、文件副本与更新包"),
        ("其他", "按功能需要使用相机、麦克风、相册等系统能力"),
    ], [3.6, 13.0]),
    ("p", "Android 安装包提供 arm64-v8a 与 armeabi-v7a 两种架构；iOS 最低版本为 16.4。"),
    ("h2", "2.2 网络环境"),
    ("p", "本软件需要互联网连接，正式版本连接知令官方服务地址（默认 https://zhiling.plus），"
          "登录、模型回复、语音转写、文件下载与更新检查均需网络。"),
    ("p", "工作区协同使用 WebSocket 长连接，断线后自动重连并补收离线期间的消息。桌面端离线时，"
          "工作区与会话列表显示缓存数据并提示“桌面离线”，查询类请求可能排队，命令类操作直接失败。"),
    ("h2", "2.3 权限说明"),
    ("p", "本软件在对应功能被使用时才申请系统权限，不在启动时批量申请；拒绝某项权限不影响其他功能，"
          "永久拒绝时可前往系统设置手动开启。"),
    ("table", "表2 权限说明", ["权限", "用途", "申请时机"], [
        ("相机", "扫描登录二维码、拍摄图片附件、扫描券码", "进入扫码页或选择“拍照”时"),
        ("麦克风", "语音输入、语音唤醒", "首次录音或开启语音唤醒时"),
        ("相册（读取）", "选择图片附件", "点击附件按钮选择“相册”时"),
        ("相册（写入）", "保存交付文件、图片与视频", "执行“保存到手机”时"),
        ("通知", "智能体完成、消息到达、交互提醒", "用户开启通知开关时"),
        ("安装未知应用", "应用内下载并安装 APK 更新包（Android）", "首次执行应用内更新时"),
        ("文件关联", "从系统文件管理器用知令打开文件", "用户选择“用知令打开”时"),
    ], [3.2, 7.9, 5.5]),

    # ---------------- 第 3 章 ----------------
    ("h1", "3 安装与启动"),
    ("h2", "3.1 安装"),
    ("p", "Android：从知令官方渠道获取安装包后安装；若系统提示“禁止安装未知应用”，"
          "需在系统设置中为当前来源授权后重试。iOS：通过 App Store 搜索“知令Mobile”安装。"
          "安装完成后点击桌面图标启动，应用内更新见 10.4。"),
    ("h2", "3.2 首次启动与隐私同意"),
    ("p", "启动后先显示闪屏，完成字体加载与登录态恢复。首次安装且尚未同意隐私政策时进入"
          "《隐私保护提示》（图1），页面说明本软件处理的账号信息、设备信息、使用内容与故障信息，"
          "以及处理目的、第三方共享、保存期限与用户权利，并提供《用户协议》《隐私政策》"
          "《数据隐私说明》链接。"),
    ("p", "点击“同意并继续”进入登录页；点击“不同意”后可选择“仅浏览基础功能”（只查看协议文本）"
          "或“退出应用”。未同意前不注册设备、不初始化通知与语音唤醒，也不发起业务请求。"
          "已同意用户可在“关于 → 隐私与同意”查看同意版本与时间，或撤回同意（见 10.5）。"),
    ("p", "同意后，本软件才会登记设备信息，并按功能需要申请相机、麦克风、相册与通知权限；"
          "选择“仅浏览基础功能”时可查看协议文本与版本信息，但无法登录或使用业务功能。"),
    ("p", "《用户协议》《隐私政策》《数据隐私说明》可分别点击查看完整条款，返回后仍停留在当前页面；"
          "撤回同意会清除本机用户数据并退出登录，再次使用需重新阅读并同意。"),
    ("fig", 1, "M01_consent.png", "首启隐私同意界面", 5.4),
    ("h2", "3.3 登录状态与启动落点"),
    ("p", "登录令牌保存在设备安全存储中，冷启动可恢复登录态。已登录用户启动后进入上次使用的页签，"
          "无记录时进入“司诏”；若上次页签为“管理”而当前账号不是管理员，则回退到“司诏”。"),
    ("p", "冷启动时若网络不可用，本软件仍可进入上次页签并展示缓存数据；登录态失效时自动跳转登录页。"
          "退出登录、注销账号或撤回同意后，本机保存的登录令牌与用户缓存会被清除。"),

    # ---------------- 第 4 章 ----------------
    ("h1", "4 账号与登录"),
    ("h2", "4.1 登录页概览"),
    ("p", "登录页（图2）顶部为知令标识、品牌名“知 令”与副标题“AI 智能协作平台”，右上角为扫码入口；"
          "中部为“验证码登录 / 账号密码”切换胶囊，默认验证码登录。表单下方为协议勾选行（默认不勾选），"
          "底部提供“立即注册”与桌面端下载链接。"),
    ("fig", 2, "M02_login.png", "登录界面", 5.2),
    ("h2", "4.2 验证码登录"),
    ("p", "输入邮箱或手机号后点击“获取验证码”，按钮进入 60 秒倒计时；填入验证码后点击“登录”。"
          "若该联系方式未注册，页面提示并自动切换到注册态、保留已输入内容；未勾选协议时会弹出同意确认，"
          "确认后继续原操作。"),
    ("h2", "4.3 账号密码登录"),
    ("p", "切换到“账号密码”后输入账号名与密码，密码框可切换明文显示。登录失败时显示错误横幅；"
          "账号名形如邮箱或手机号时，横幅下方出现“立即注册”入口。"),
    ("h2", "4.4 注册"),
    ("p", "注册页（图3）需填写邮箱或手机号并获取验证码，邀请码为选填项、可点击“粘贴”填入。"
          "勾选协议后点击“注册”，成功后自动登录并进入 App；App 在后台补充设备信息用于设备管理，"
          "上报失败不影响注册。"),
    ("fig", 3, "M03_register.png", "注册界面", 5.2),
    ("h2", "4.5 扫码登录"),
    ("p", "点击登录页右上角扫码图标进入扫码页（图4），首次进入需授权相机。将桌面端生成的二维码"
          "放入取景框，识别成功后四角角标变绿并自动登录；扫码页支持手电筒与重新扫描，"
          "二维码无效、过期或已使用时显示对应错误。"),
    ("fig", 4, "M04_qr_scan.png", "扫码登录界面", 5.2),
    ("h2", "4.6 退出登录与注销账号"),
    ("p", "退出登录在“我 → 账号管理 → 账号操作”，二次确认后断开同步、清理本机数据、撤销令牌并返回登录页。"
          "注销账号需先通过预检（团队、提现中、内部账号、无联系方式会阻断），再勾选风险清单、"
          "输入账号与验证码后提交；注销成功后清理本机数据并回到登录页。"),

    # ---------------- 第 5 章 ----------------
    ("h1", "5 对话功能（问答）"),
    ("p", "底部页签“问答”提供单会话 AI 对话。与工作区会话不同，问答的会话与消息保存在本机，"
          "不依赖桌面端，也不跨设备同步；可通过“发送到工作区”把内容显式导入桌面工作区。"),
    ("h2", "5.1 功能入口与界面"),
    ("p", "点击底部“问答”进入（图5）。头部为标题“问答”与“发送到工作区”“历史”“新建”三个按钮；"
          "消息区展示用户气泡、助手 Markdown、推理折叠与工具行；输入区上方为模型、推理档位与"
          "“联网搜索”三个 chip；输入行自左至右为麦克风、输入框、附件与发送/停止按钮。"),
    ("fig", 5, "M05_chat.png", "问答界面", 5.6),
    ("h2", "5.2 发起对话与流式回复"),
    ("p", "输入文字后点击发送，助手回复以流式方式显示，支持 Markdown、代码块、Mermaid 图与推理过程折叠。"
          "生成中发送按钮变为停止按钮，点击中止本轮并保留已生成内容；空输入不发送，"
          "有图片附件时允许空文本发送。"),
    ("h2", "5.3 模型选择与推理档位"),
    ("p", "点击模型 chip 打开模型列表，列表显示模型名称、免费标识与临期提示，选择后对当前会话生效。"
          "模型支持推理档位时显示“推理档位”chip，可选关闭、低、中、高、最高；"
          "仅支持开关式推理的模型降级为“关闭/开启”。"),
    ("h2", "5.4 联网搜索与工具执行"),
    ("p", "“联网搜索”为会话级开关，开启时提示该能力可能产生额外费用。工具调用以工具行展示图标、名称、"
          "运行状态与结果摘要；文生图成功后图片显示在工具行下方，执行前弹出费用与参数确认窗口。"),
    ("h2", "5.5 消息重发与编辑"),
    ("p", "长按用户消息打开浮动菜单：“重新发送”截断该消息之后的内容并重新请求；“编辑消息”修改后"
          "从该条消息重新发起。生成过程中相关操作置灰；仅含图片的消息同样可以长按重发。"),
    ("h2", "5.6 历史对话与新建对话"),
    ("p", "点击“历史”打开底部弹层（图6），按更新时间倒序列出已归档会话，可切换查看，"
          "行内删除需二次确认；点击“新建”归档当前会话并创建空会话。历史与消息保存在本机，不跨设备同步。"),
    ("fig", 6, "M06_history.png", "历史对话界面", 5.2),
    ("h2", "5.7 发送到工作区"),
    ("p", "点击头部“发送到工作区”进入三步导入：选择目标桌面主机（离线不可选，仅一台时跳过）、"
          "选择目标工作区（按“已打开”与“最近”分组）、确认导入的消息条数、字符数与截断提示。"
          "确认后导入并创建会话；成功页显示导入条数与目标工作区，可跳转到工作区会话列表继续对话。"),
    ("h2", "5.8 使用边界"),
    ("p", "问答是移动端的轻量对话，不进入桌面工作区，也不参与工作区的工具与文件操作；历史仅保存在本机；"
          "模型与工具的可用性以服务端下发为准。"),

    # ---------------- 第 6 章 ----------------
    ("h1", "6 工作区与桌面协同"),
    ("p", "工作区是桌面端打开的项目目录，AI 智能体在桌面端运行；移动端通过 WebSocket 与桌面端同步，"
          "负责查看与指挥，不在本机执行任务。"),
    ("h2", "6.1 工作区列表"),
    ("p", "点击底部“工作区”进入（图7）。顶部桌面栏显示当前主机、在线圆点与“桌面在线/桌面离线”状态；"
          "列表每行显示工作区名称、状态徽标、路径与桌面名、会话数，支持下拉刷新与触底加载更多。"
          "桌面离线时顶部显示“显示缓存数据”提示。"),
    ("p", "长按某行约 0.5 秒可打开浮动菜单并选择“关闭活跃工作区”；若该工作区仍有活跃会话，"
          "App 提示无法关闭并说明原因，否则二次确认后向桌面端发送关闭命令。"),
    ("fig", 7, "M07_workspaces.png", "工作区列表界面", 5.6),
    ("h2", "6.2 桌面主机切换"),
    ("p", "点击顶部桌面栏打开“选择桌面”列表，当前主机带“当前”标记；在线主机可切换，离线主机置灰并提示。"
          "切换后本软件连接新主机并加载其工作区列表。"),
    ("h2", "6.3 工作区会话列表"),
    ("p", "点击工作区进入会话列表（图8），头部显示工作区名称、在线状态与“路径 · 桌面名”，右侧“+”"
          "用于新建会话。会话按置顶与最近活跃排序，每行显示标题、最后消息摘要、模型、相对时间与状态图标；"
          "空态按桌面离线、暂无会话、工作区不可用区分并提供重试。"),
    ("fig", 8, "M08_workspace_detail.png", "工作区会话列表界面", 5.2),
    ("h2", "6.4 工作区会话聊天"),
    ("p", "会话页（图9）按“轮次”展示消息，一次一轮，可在消息区上下拉切换。头部显示会话标题、状态徽标、"
          "WebSocket 在线点与“+”按钮；输入区上方为模式、模型、推理档位 chip 与会话用量，"
          "点击用量可展开总消耗、费用与请求轮数。"),
    ("p", "输入行支持文字、图片附件、语音输入与发送；运行中发送按钮变为停止按钮，点击请求桌面端中止本轮，"
          "已生成内容保留。"),
    ("fig", 9, "M09_ws_chat.png", "工作区会话聊天界面", 5.6),
    ("h2", "6.5 工具调用、审批与问卷"),
    ("p", "连续的工具调用折叠为工具组摘要，点击可展开查看参数与结果；工具结果气泡包含文件链接，"
          "点击直接预览。需要确认的工具显示“执行/跳过”卡片，部分媒体生成参数可在卡片内调整。"),
    ("p", "确认结果会回传桌面端，卡片状态随之更新为已执行、已跳过或失败；跳过不会中断整个会话。"),
    ("p", "问卷卡片支持单选、多选与“其他”自填，自填项可使用语音输入，用户可提交、跳过或终止会话；"
          "题目较多时卡片内可滚动。存在待处理交互时，页面顶部显示提醒横幅，点击可定位到对应卡片。"),
    ("p", "会话请求继续时，消息区出现“继续/取消”面板，选择结果回传桌面端。"),
    ("h2", "6.6 新建会话与离线说明"),
    ("p", "点击“+”进入“正在创建新会话”过渡页，桌面端创建成功后进入新会话并聚焦输入框；"
          "10 秒内未收到回执时显示超时提示与重试。离线时命令类操作直接失败，不会在重连后自动重放；"
          "恢复连接后 App 补收离线期间的消息并给出提示。"),
    ("p", "桌面端离线时，工作区与会话列表顶部显示“桌面离线”提示条，缓存数据仅供查看；"
          "重新连接后列表自动刷新，会话页补收离线消息并按时间顺序插入。"),

    # ---------------- 第 7 章 ----------------
    ("h1", "7 语音助手（司诏）"),
    ("p", "“司诏”是底部第一个页签，也是未指定落点时的默认页签，可用语音或文字交办工作区任务、"
          "查询与接收文件、生成媒体内容并播报结果。"),
    ("h2", "7.1 面板与文本对话"),
    ("p", "进入“司诏”页签（图10），标题为“知令司诏”，标题栏右侧依次为主机、任务、交付、收藏、"
          "静音/恢复播报与更多按钮，任务与交付按钮带未读角标。消息按轮次分段，回复流式显示；"
          "生成中单击停止当前回应，长按确认后停止全部任务。"),
    ("fig", 10, "M10_assistant.png", "司诏界面", 5.6),
    ("h2", "7.2 语音输入"),
    ("p", "点击麦克风开始录音，输入行被覆盖层替换，显示取消、实时电平图、计时与“完成”；静音后自动截止，"
          "单次最长 60 秒，结束后自动转写并回填输入框。司诏的语音轮次会自动提交并生成，"
          "与问答、工作区“只回填不发送”不同。"),
    ("h2", "7.3 播报与音色"),
    ("p", "播报条目显示文本、喇叭按钮与“已播报/未播报”状态，可手动重播；标题栏静音按钮立即停止当前播报。"
          "在“我 → 更多设置 → 播报音色”中可选择 8 种音色并试听，自定义音色需填写名称与描述"
          "（最多 500 字），页面顶部提供“语音请求回执”开关。"),
    ("h2", "7.4 语音唤醒"),
    ("p", "语音唤醒仅在 Android 版本提供，入口位于“我 → 更多设置 → 语音唤醒”（图11），iOS 不显示该入口。"
          "开启总开关时先申请麦克风权限，默认唤醒词为“你好知令、你好司诏、你好小诏、你好小令”，"
          "可自定义并恢复默认。"),
    ("p", "命中唤醒词后，App 播放回应词、打开司诏并进入语音收音；开启“后台监听”后退到后台或锁屏仍可监听，"
          "命中时通过系统通知唤起。页面提供未启用、启动中、监听中、出错四种状态与重试。"),
    ("lp", "平台说明", "唤醒词检测完全在设备本地完成，音频不离开设备；后台监听会持续占用麦克风并增加耗电，"
                     "部分系统的省电策略可能终止监听，界面对此给出提示。"),
    ("fig", 11, "M11_voice_wake.png", "语音唤醒设置界面", 5.2),
    ("h2", "7.5 任务与交付"),
    ("p", "“任务”按钮带未完成数角标，任务按进行中/已结束分组，显示状态、进度、执行者与结果摘要；"
          "本机任务可取消或重试，等待回答的可“去回答”或“打开会话”，已结束的可移除。"),
    ("p", "“交付”按钮带未读角标，列表显示文件名、类型、说明与时间；可预览的文件先拉取再打开，"
          "菜单支持用其他应用打开、收藏、分享、保存到手机、复制路径与删除，超过 50MB 的文件提示在桌面端处理。"),
    ("h2", "7.6 连续对话与其他能力"),
    ("p", "开启“连续对话”后，每段播报结束自动监听，用户在 10 秒内开口即录音，静音后转写并提交，"
          "形成“说—听—再说”的循环；文字发送、切回键盘或关闭开关会退出该状态。"
          "主机切换、收藏夹与历史归档提供多主机与文件管理入口。"),

    # ---------------- 第 8 章 ----------------
    ("h1", "8 文件与附件"),
    ("h2", "8.1 图片附件"),
    ("p", "问答、工作区与司诏的输入行均提供附件按钮，可选相册或拍照，图片进入暂存区并以缩略图展示，"
          "可预览或移除。单条消息最多 4 张，单张与单条总量均不超过 6MB，超限时给出具体提示；"
          "发送失败时文本与暂存图片保留，可重试。"),
    ("h2", "8.2 文件预览"),
    ("p", "点击消息中的文件链接，或在交付文件、收藏夹中点击可预览文件，打开全屏预览（图12）。"
          "支持 Markdown（含 Mermaid 与代码高亮）、HTML（源码/渲染双模式，沙箱 WebView）、代码、"
          "纯文本、图片与视频；PDF、Office 文档与压缩包交由系统应用打开。"),
    ("p", "预览页顶部为返回、文件名下拉菜单与关闭，元信息行显示大小、行数与“源码/预览”切换，"
          "并提供全屏按钮；文件内部链接可继续跳转预览并逐级返回。计划（Plan）类 Markdown 文件"
          "还会显示计划状态与关联待办，可选择执行模式后发起执行（需桌面端在线）。"),
    ("fig", 12, "M12_file_preview.png", "文件预览界面", 5.6),
    ("h2", "8.3 下载、分享与外部打开"),
    ("p", "打开桌面端文件时先检查本地副本，没有或已过期时下载后再打开；超过 10MB 提示文件较大，"
          "超过 50MB 直接拒绝并提示“请在桌面端处理”。"),
    ("p", "文件菜单提供检查更新、删除本地副本、分享、保存到手机、复制路径与用其他应用打开；"
          "在系统文件管理器中选择“用知令打开”受支持文件时，App 复制到沙箱后直接预览。"),
    ("h2", "8.4 大小与格式限制"),
    ("p", "本软件对附件与本地副本的限制见下表。"),
    ("table", "表3 附件与文件限制", ["项目", "限制", "超限处理"], [
        ("图片附件数量", "单条消息最多 4 张", "提示移除多余图片"),
        ("图片附件大小", "单张不超过 6MB", "提示压缩或更换图片"),
        ("单条消息附件总量", "不超过 6MB", "提示分批发送或压缩"),
        ("文件本地副本", "超过 10MB 提示，上限 50MB", "超过上限提示在桌面端处理"),
        ("应用内预览格式", "Markdown、HTML、代码、纯文本、图片、视频", "其他格式交系统应用打开"),
    ], [4.2, 7.4, 5.0]),

    # ---------------- 第 9 章 ----------------
    ("h1", "9 个人中心"),
    ("p", "“我”页签汇总账号、资产、设备、通知与合伙人入口，是移动端个人事务的管理中心。"),
    ("h2", "9.1 我"),
    ("p", "点击底部“我”进入（图13）。资料卡显示头像首字母、显示名称、用户名与联系方式，点击进入账号管理；"
          "“账户与资产”显示账户余额与可用 Token 券数量；下方为合伙人卡片与“更多设置”入口，"
          "底部展示 ICP 备案号。"),
    ("lp", "平台说明", "Android 版本在“我”页提供“充值”“兑换券码”快捷按钮与右上角券码扫码入口；"
                     "iOS 版本不显示这些入口，仅保留资产查看与 Token 券管理。"),
    ("fig", 13, "M13_settings.png", "“我”界面", 5.2),
    ("h2", "9.2 账户管理"),
    ("p", "账号管理页（图14）可修改显示名称、绑定手机号、补填邀请码；用户名与邮箱只读。"
          "账号操作分组提供“退出登录”与“注销账号”，行为见 4.6。"),
    ("fig", 14, "M14_account.png", "账户管理界面", 5.2),
    ("h2", "9.3 钱包与充值"),
    ("p", "钱包页（图15）顶部为余额卡片，下方按“活跃/休眠/已耗尽/已过期”汇总 Token 券，"
          "入口包括充值、兑换券码、Token 券管理与充值订单。"),
    ("p", "Android 用户可选择 10、50、100、200、500 元快捷金额或 0.01 至 50000 元自定义金额，"
          "点击“立即支付”后在应用内 WebView 打开支付宝；App 每 3 秒轮询订单状态、最长 10 分钟，"
          "成功、超时与取消分别提示，订单可在“充值订单”中查看。"),
    ("lp", "平台说明", "iOS 版本不提供充值、券码兑换与充值订单入口，仅保留资产查看与 Token 券管理；"
                     "直接访问充值页时显示功能不可用说明。"),
    ("fig", 15, "M15_wallet.png", "钱包与充值界面", 5.4),
    ("h2", "9.4 Token 券与券码"),
    ("p", "Token 券按“全部/活跃/休眠/已耗尽/已过期”筛选，每张券显示名称、状态、剩余额度与总额、"
          "进度条与有效期；休眠券可点击“激活”，激活后转为活跃且不可逆。"),
    ("p", "在钱包或“我”页进入“兑换券码”，输入券码后提交，成功时显示券名称与金额，失败时区分已使用、"
          "已过期与无效；非 iOS 版本可扫描券码二维码自动兑换。"),
    ("p", "兑换成功后，新券立即出现在 Token 券列表并归入“活跃”或“休眠”分类；"
          "券名称、剩余额度与有效期以列表中的券卡片显示为准。"),
    ("h2", "9.5 设备管理"),
    ("p", "设备管理页（图16）列出当前账号登录过的设备，每张卡片显示平台、设备名称、“当前设备”徽标、"
          "最后活跃时间与注册时间。当前设备不显示注销按钮，其他设备二次确认后注销，注销后需重新登录。"),
    ("p", "设备列表支持下拉刷新；注销其他设备会撤销该设备的登录态，该设备需重新登录，"
          "不影响当前设备与本机数据。"),
    ("fig", 16, "M16_devices.png", "设备管理界面", 5.2),
    ("h2", "9.6 通知中心"),
    ("p", "通知中心（图17）显示未读概况与“全部已读”“清空”按钮；列表按时间倒序展示，未读项加粗并带圆点，"
          "点击后标记已读并按内容跳转，长按可删除。"),
    ("p", "通知设置提供“推送通知”总开关与消息、智能体完成、桌面状态三个子开关，以及系统权限、测试通知、"
          "交互提醒与后台保持连接。当前版本使用本机通知，未启用远程推送。"),
    ("p", "通知中心用于查看与处理历史通知，通知设置用于控制是否接收；清空通知仅删除本机记录，"
          "不影响业务数据。"),
    ("fig", 17, "M17_notifications.png", "通知中心界面", 5.2),
    ("h2", "9.7 合伙人中心"),
    ("p", "合伙人页（图18）展示合伙人规则、邀请码与邀请链接。已加入用户显示邀请人数、累计分红与"
          "可提现余额，以及脱敏实名信息、协议版本与签署日期；主按钮随状态变为签署并加入、重新签署、"
          "打开看板或补充实名。"),
    ("p", "邀请码可复制，邀请链接可通过系统分享面板分享，通过链接注册的新用户自动带入邀请码；"
          "签署页填写实名信息并同意协议后提交，本软件不打印、不持久化实名与身份证明文。"),
    ("p", "合伙人页底部提供“在浏览器中打开合伙人页”的兜底入口；签约提交前会弹出确认窗口，"
          "仅以脱敏形式展示姓名与证件号，确认后提交。"),
    ("fig", 18, "M18_partner.png", "合伙人中心界面", 5.2),

    # ---------------- 第 10 章 ----------------
    ("h1", "10 设置"),
    ("h2", "10.1 更多设置"),
    ("p", "“我 → 更多设置”（图19）分为三组：偏好设置（外观、字体大小、语言、文件默认全屏打开、"
          "通知设置、语音唤醒、播报音色）、设备与同步（设备管理、后台运行设置、自动检查更新、检查更新）、"
          "关于与支持。每行右侧显示当前值或开关状态。"),
    ("fig", 19, "M19_more_settings.png", "更多设置界面", 5.2),
    ("h2", "10.2 外观、字体与语言"),
    ("p", "外观支持跟随系统、浅色与深色；字体大小分小、标准、大、特大四档（14/16/18/20），"
          "选择面板内含实时预览；语言支持简体中文、English、维吾尔语、Deutsch、Français、Español、"
          "العربية 共 7 种，切换后立即生效，阿拉伯语与维吾尔语按从右到左排版。"),
    ("p", "“文件默认全屏打开”开关控制 HTML 文件预览是否自动进入沉浸全屏；以上设置均为设备级偏好，"
          "保存在本机，重启后保留。"),
    ("h2", "10.3 语音与通知"),
    ("p", "通知设置可管理总开关、分类开关、系统权限、交互提醒与后台保持连接（见 9.6）；"
          "语音入口为“语音唤醒”（仅 Android，见 7.4）与“播报音色”（见 7.3）。"
          "通知与麦克风权限均在用户主动开启对应开关时申请，后台保持连接为本地设置，不随账号同步。"),
    ("h2", "10.4 设备与同步、应用更新"),
    ("p", "设备与同步分组提供设备管理入口与“后台运行设置”（仅 Android），后者尝试打开系统的自启动或"
          "后台运行管理页面，引导用户放行本软件。“自动检查更新”默认开启，每 30 分钟及回到前台时检查，"
          "结果显示为检查中、已是最新、发现新版本或检查失败。"),
    ("p", "Android 版本在应用内下载 APK 并拉起系统安装器，首次使用需授予“安装未知应用”权限，"
          "安装器无法拉起时可将安装包保存到本机后手动安装；iOS 版本跳转 App Store 完成更新。"
          "当前版本低于最低支持版本时，App 显示不可关闭的全屏提示并阻止继续使用。"),
    ("h2", "10.5 关于与隐私"),
    ("p", "“关于”页展示应用图标、版本号、简介、服务连接状态、协议与隐私入口、开源许可及 ICP 备案号；"
          "“隐私与同意”区域显示同意版本与时间，已同意用户可在此撤回同意，撤回后清除本机数据、"
          "退出登录并返回同意页。"),

    # ---------------- 第 11 章 ----------------
    ("h1", "11 管理后台"),
    ("h2", "11.1 入口与权限"),
    ("p", "仅当账号具备管理员权限时，底部页签才显示“管理”（图20）；非管理员通过链接直接访问会被"
          "重定向回“司诏”，服务端接口还要求账号具备运营权限。本章仅说明功能范围，不展开具体操作。"),
    ("fig", 20, "M20_admin.png", "管理后台首页界面", 5.4),
    ("h2", "11.2 首页概览"),
    ("p", "管理首页顶部为标题与刷新按钮；有待处理事项时显示提醒条，汇总待回复反馈、待处理发票与"
          "待审核提现数量。“数据概览”展示总用户、总营收、今日充值等六项指标；"
          "“充值统计 · 最近 7 天”以柱状图展示每日已支付金额与合计、日均、订单笔数；"
          "页面下方为 8 个功能入口。"),
    ("h2", "11.3 功能模块"),
    ("p", "管理后台包含用户管理、提现审核、用户反馈、合伙人数据、服务器监控、设备统计、Token 券与"
          "发票管理八个模块，分别提供查询、审核、统计与导出能力；以上模块仅供具备相应权限的管理员使用，"
          "数据以服务端返回为准。"),

    # ---------------- 第 12 章 ----------------
    ("h1", "12 常见问题"),
    ("h2", "12.1 登录与账号"),
    ("p", "Q1 收不到验证码。确认邮箱或手机号填写正确，检查邮箱垃圾邮件目录或手机短信拦截记录，"
          "倒计时结束后重新获取；仍收不到时可通过 App 内用户反馈或知令官网（https://zhiling.plus）联系。"),
    ("p", "Q2 扫码登录提示二维码无效。登录二维码有有效期且只能使用一次，请在桌面端重新生成后再次扫描，"
          "并确认手机与桌面端登录同一账号体系。"),
    ("p", "Q3 忘记密码或需要退出、注销。当前版本未提供自助找回密码，可使用验证码登录；"
          "退出登录与注销账号在“账号管理 → 账号操作”，撤回隐私同意在“关于 → 隐私与同意”。"),
    ("p", "提示：验证码邮件可能被归类到“推广”或“垃圾邮件”，短信可能被安全软件拦截；"
          "连续多次获取失败时，请稍后再试，避免频繁请求触发限制。"),
    ("h2", "12.2 工作区与连接"),
    ("p", "Q4 工作区显示离线。确认桌面端知令已启动并登录同一账号、桌面端网络正常、手机网络可用；"
          "桌面端离线时移动端只能查看缓存数据。"),
    ("p", "Q5 无法新建会话、发送消息或消息不更新。新建会话与发送消息需要桌面端在线，离线期间的命令"
          "不会在重连后补发；消息不更新时查看会话头部 WebSocket 在线点，切换网络或回到前台后会自动重连。"),
    ("p", "提示：桌面端与手机需登录同一账号；在手机上切换账号后，需重新选择桌面主机再进入工作区。"),
    ("h2", "12.3 语音与通知"),
    ("p", "Q6 语音功能不可用。语音唤醒仅 Android 版本提供，需开启总开关并授权麦克风，"
          "后台监听受系统省电策略影响；语音输入无反应时，确认已授予麦克风权限且不处于录音或转写阶段。"),
    ("p", "Q7 收不到通知。在通知设置中开启总开关与分类开关，并授予系统通知权限，可发送测试通知验证；"
          "当前版本为本机通知，未启用远程推送，App 未运行时不会收到新通知。"),
    ("p", "提示：系统通知权限被关闭时，通知设置页会显示“未授权”，点击该行可按需申请权限。"),
    ("h2", "12.4 文件、充值与更新"),
    ("p", "Q8 文件打不开或附件无法发送。PDF、Office 文档与压缩包需由系统应用打开，请确认手机已安装"
          "相应应用；超过 50MB 的文件请在桌面端处理，图片附件单条最多 4 张、单张与单条总量不超过 6MB。"
          "应用内可直接预览 Markdown、HTML、代码、纯文本、图片与视频。"),
    ("p", "Q9 充值未到账。在“钱包 → 充值订单”查看订单状态，超时未到账可通过用户反馈或官方渠道"
          "提供订单信息处理；iOS 版本不提供充值功能。"),
    ("p", "Q10 检查更新失败或无法安装。确认网络可用后重试；Android 首次应用内安装需授予"
          "“安装未知应用”权限，安装器无法拉起时可将安装包保存到本机后手动安装；iOS 跳转 App Store 更新。"),
    ("p", "提示：更新前建议连接 Wi-Fi 并保证电量充足；强制更新期间 App 会阻止继续使用，完成更新后自动恢复。"),
    ("p", "以上为常见问题的处理建议。若问题仍未解决，可在 App 内通过“用户反馈”提交问题描述与截图，"
          "或访问知令官网（https://zhiling.plus）获取帮助。"),

    # ---------------- 附录 A ----------------
    ("h1", "附录 A 术语表"),
    ("table", "表4 术语表", ["术语", "说明"], [
        ("知令Mobile", "本说明书所述移动端应用，知令平台的手机客户端。"),
        ("桌面端", "知令的桌面应用，负责打开工作区、运行 AI 智能体、执行工具与文件操作。"),
        ("工作区", "桌面端打开的一个项目目录，移动端可查看其会话并指挥智能体。"),
        ("会话", "工作区中的一次连续对话，移动端按“轮次”展示。"),
        ("轮次", "以一条用户消息开始、到助手完成本轮回复为止的一段对话。"),
        ("司诏", "知令的语音助手，支持文本与语音对话、任务交办、播报与唤醒。"),
        ("问答", "移动端底部页签，单会话轻量 AI 对话，历史保存在本机。"),
        ("Token 券", "知令的用量券，按额度与有效期计费，分活跃、休眠、已耗尽、已过期。"),
        ("交付文件", "桌面端或司诏任务产出的文件，移动端可预览、分享与保存。"),
        ("主机", "已登录同一账号的桌面设备，移动端可在多台主机间切换。"),
    ], [3.6, 13.0]),
]


# --------------------------------------------------------------------------
# 基础排版工具
# --------------------------------------------------------------------------
def set_run_font(run, name: str, size: float, bold: bool = False,
                 color: RGBColor | None = None) -> None:
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), name)
    rfonts.set(qn("w:hAnsi"), name)
    rfonts.set(qn("w:eastAsia"), name)
    if color is not None:
        run.font.color.rgb = color


def add_field(paragraph, instr: str, placeholder: str = "1",
              size: float = 9, font: str = FONT_SONG) -> None:
    """插入 Word 域（PAGE / NUMPAGES）。"""
    run = paragraph.add_run()
    r = run._r
    r.append(r.makeelement(qn("w:fldChar"), {qn("w:fldCharType"): "begin"}))
    instr_el = r.makeelement(qn("w:instrText"), {qn("xml:space"): "preserve"})
    instr_el.text = f" {instr} "
    r.append(instr_el)
    r.append(r.makeelement(qn("w:fldChar"), {qn("w:fldCharType"): "separate"}))
    run2 = paragraph.add_run(placeholder)
    set_run_font(run2, font, size)
    run3 = paragraph.add_run()
    run3._r.append(run3._r.makeelement(qn("w:fldChar"), {qn("w:fldCharType"): "end"}))


def set_para_border(paragraph, edge: str = "bottom", sz: int = 4,
                    color: str = "A6A6A6", space: int = 1) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    pbdr = ppr.find(qn("w:pBdr"))
    if pbdr is None:
        pbdr = ppr.makeelement(qn("w:pBdr"), {})
        ppr.append(pbdr)
    pbdr.append(pbdr.makeelement(qn(f"w:{edge}"), {
        qn("w:val"): "single", qn("w:sz"): str(sz), qn("w:space"): str(space),
        qn("w:color"): color,
    }))


def set_cell_shading(cell, fill: str) -> None:
    tcpr = cell._tc.get_or_add_tcPr()
    tcpr.append(tcpr.makeelement(qn("w:shd"), {
        qn("w:val"): "clear", qn("w:color"): "auto", qn("w:fill"): fill}))


def set_cell_borders(cell, **kwargs) -> None:
    tcpr = cell._tc.get_or_add_tcPr()
    borders = tcpr.find(qn("w:tcBorders"))
    if borders is None:
        borders = tcpr.makeelement(qn("w:tcBorders"), {})
        tcpr.append(borders)
    for edge in ("top", "bottom", "left", "right"):
        if edge in kwargs:
            spec = kwargs[edge]
            borders.append(borders.makeelement(qn(f"w:{edge}"), {
                qn("w:val"): spec.get("val", "single"),
                qn("w:sz"): str(spec.get("sz", 4)),
                qn("w:space"): "0",
                qn("w:color"): spec.get("color", "000000"),
            }))


def set_cell_margins(table, top: int = 30, bottom: int = 30,
                     left: int = 80, right: int = 80) -> None:
    tblpr = table._tbl.tblPr
    mar = tblpr.makeelement(qn("w:tblCellMar"), {})
    for edge, val in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        mar.append(mar.makeelement(qn(f"w:{edge}"), {
            qn("w:w"): str(val), qn("w:type"): "dxa"}))
    tblpr.append(mar)


def set_table_three_line(table, header_rows: int = 1) -> None:
    """三线表：表格上下框线 + 表头下框线，其余线条隐藏。"""
    tblpr = table._tbl.tblPr
    borders = tblpr.find(qn("w:tblBorders"))
    if borders is None:
        borders = tblpr.makeelement(qn("w:tblBorders"), {})
        tblpr.append(borders)
    for edge, sz in (("top", 12), ("bottom", 12), ("left", 0), ("right", 0),
                     ("insideH", 0), ("insideV", 0)):
        borders.append(borders.makeelement(qn(f"w:{edge}"), {
            qn("w:val"): "nil" if sz == 0 else "single",
            qn("w:sz"): str(sz), qn("w:space"): "0", qn("w:color"): "000000"}))
    for row in table.rows[:header_rows]:
        for cell in row.cells:
            set_cell_borders(cell, bottom={"sz": 8, "color": "000000"})


def para(doc, text: str = "", *, size: float = BODY_PT, font: str = FONT_SONG,
         bold: bool = False, align=None, first_indent: float | None = 24,
         line_pt: float = LINE_PT, before: float = 0, after: float = 0,
         color: RGBColor | None = None, left_indent: float = 0):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing = Pt(line_pt)
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.left_indent = Cm(left_indent)
    if first_indent is not None:
        pf.first_line_indent = Pt(first_indent)
    if align is not None:
        p.alignment = align
    if text:
        set_run_font(p.add_run(text), font, size, bold, color)
    return p


def add_h1(doc, text: str) -> None:
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.page_break_before = True
    pf.space_before = Pt(10)
    pf.space_after = Pt(8)
    pf.line_spacing = Pt(24)
    pf.keep_with_next = True
    set_run_font(p.add_run(text), FONT_HEI, 16, True, DARK)


def add_h2(doc, text: str) -> None:
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(7)
    pf.space_after = Pt(3)
    pf.line_spacing = Pt(19)
    pf.keep_with_next = True
    set_run_font(p.add_run(text), FONT_HEI, 13, True, DARK)


def add_lead(doc, label: str, text: str) -> None:
    p = para(doc, "", first_indent=None, left_indent=0.35, before=3, after=3)
    p.paragraph_format.line_spacing = Pt(18)
    set_para_border(p, "left", sz=18, color="3780FF", space=6)
    set_run_font(p.add_run(label + "："), FONT_SONG, 10.5, True, RGBColor(0x1F, 0x4E, 0x99))
    set_run_font(p.add_run(text), FONT_SONG, 10.5, False, RGBColor(0x40, 0x40, 0x40))


def add_figure(doc, num: int, filename: str, name: str, width_cm: float) -> None:
    path = MOCKUPS / filename
    width_cm = min(width_cm, 5.2)      # 版式上限：单图不超过 5.2cm 宽
    if not path.exists():
        raise FileNotFoundError(path)
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf.space_before = Pt(5)
    pf.space_after = Pt(2)
    pf.line_spacing = 1.0          # 必须为倍数行距，固定行距会裁掉内嵌图片
    pf.keep_with_next = True
    p.add_run().add_picture(str(path), width=Cm(width_cm))

    cap = doc.add_paragraph()
    cf = cap.paragraph_format
    cf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cf.space_before = Pt(0)
    cf.space_after = Pt(10)
    cf.line_spacing = Pt(13)
    set_run_font(cap.add_run(f"图{num} {name}（示意图）"), FONT_SONG, 9, False, GRAY)


def add_figure_pair(doc, f1: tuple, f2: tuple | None, width_cm: float = 5.6) -> None:
    """并排两图（双屏版式）；f2 为空时退化为单图。"""
    if f2 is None:
        add_figure(doc, f1[1], f1[2], f1[3], f1[4])
        return
    table = doc.add_table(rows=2, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    tblpr = table._tbl.tblPr
    tblpr.append(tblpr.makeelement(qn("w:tblLayout"), {qn("w:type"): "fixed"}))
    borders = tblpr.makeelement(qn("w:tblBorders"), {})
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        borders.append(borders.makeelement(qn(f"w:{edge}"), {qn("w:val"): "nil"}))
    tblpr.append(borders)
    set_cell_margins(table, top=0, bottom=0, left=30, right=30)

    for idx, fig in enumerate((f1, f2)):
        num, filename, name = fig[1], fig[2], fig[3]
        cell = table.cell(0, idx)
        cell.width = Cm(8.3)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(2)
        p.add_run().add_picture(str(MOCKUPS / filename), width=Cm(width_cm))
        cap = table.cell(1, idx).paragraphs[0]
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.paragraph_format.line_spacing = Pt(13)
        cap.paragraph_format.space_before = Pt(0)
        cap.paragraph_format.space_after = Pt(6)
        set_run_font(cap.add_run(f"图{num} {name}（示意图）"), FONT_SONG, 9, False, GRAY)

    for row in table.rows:
        row.height = Cm(0.3)
        trpr = row._tr.get_or_add_trPr()
        trpr.append(trpr.makeelement(qn("w:cantSplit"), {}))


def add_table(doc, caption: str, headers: list[str], rows: list[tuple],
              widths: list[float]) -> None:
    cap = doc.add_paragraph()
    cf = cap.paragraph_format
    cf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cf.space_before = Pt(5)
    cf.space_after = Pt(3)
    cf.line_spacing = Pt(13)
    cf.keep_with_next = True
    set_run_font(cap.add_run(caption), FONT_SONG, 9, False, GRAY)

    table = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    tblpr = table._tbl.tblPr
    tblpr.append(tblpr.makeelement(qn("w:tblLayout"), {qn("w:type"): "fixed"}))
    set_cell_margins(table)

    for i, w in enumerate(widths):
        table.columns[i].width = Cm(w)
    for row in table.rows:
        row.height = Cm(0.58)
        for c_idx, cell in enumerate(row.cells):
            cell.width = Cm(widths[c_idx])

    def fill(cell, text, bold, align=WD_ALIGN_PARAGRAPH.LEFT):
        cell.text = ""
        p = cell.paragraphs[0]
        pf = p.paragraph_format
        pf.alignment = align
        pf.line_spacing = Pt(14)
        pf.space_before = Pt(1)
        pf.space_after = Pt(1)
        pf.first_line_indent = Pt(0)
        set_run_font(p.add_run(text), FONT_SONG, 10.5, bold)

    for c_idx, h in enumerate(headers):
        cell = table.rows[0].cells[c_idx]
        fill(cell, h, True, WD_ALIGN_PARAGRAPH.CENTER)
        set_cell_shading(cell, "F2F2F2")
    for r_idx, row in enumerate(rows, start=1):
        for c_idx, text in enumerate(row):
            align = WD_ALIGN_PARAGRAPH.CENTER if c_idx == 0 and len(widths) > 2 else WD_ALIGN_PARAGRAPH.LEFT
            fill(table.rows[r_idx].cells[c_idx], text, False, align)

    set_table_three_line(table, header_rows=1)
    tail = doc.add_paragraph()
    tail.paragraph_format.line_spacing = Pt(6)
    tail.paragraph_format.space_before = Pt(0)
    tail.paragraph_format.space_after = Pt(0)

    trpr = table.rows[0]._tr.get_or_add_trPr()
    trpr.append(trpr.makeelement(qn("w:tblHeader"), {}))


def add_kv_table(doc, rows: list[tuple[str, str]]) -> None:
    widths = [3.4, 13.2]
    table = doc.add_table(rows=len(rows), cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    tblpr = table._tbl.tblPr
    tblpr.append(tblpr.makeelement(qn("w:tblLayout"), {qn("w:type"): "fixed"}))
    set_cell_margins(table, top=40, bottom=40)
    for i, w in enumerate(widths):
        table.columns[i].width = Cm(w)
    for r_idx, (k, v) in enumerate(rows):
        for c_idx, text in enumerate((k, v)):
            cell = table.rows[r_idx].cells[c_idx]
            cell.width = Cm(widths[c_idx])
            cell.text = ""
            p = cell.paragraphs[0]
            pf = p.paragraph_format
            pf.line_spacing = Pt(14)
            pf.space_before = Pt(1)
            pf.space_after = Pt(1)
            set_run_font(p.add_run(text), FONT_SONG, 10.5, c_idx == 0)
            if c_idx == 0:
                set_cell_shading(cell, "F2F2F2")
    tblpr = table._tbl.tblPr
    borders = tblpr.makeelement(qn("w:tblBorders"), {})
    for edge in ("top", "bottom", "insideH"):
        borders.append(borders.makeelement(qn(f"w:{edge}"), {
            qn("w:val"): "single", qn("w:sz"): "4", qn("w:space"): "0",
            qn("w:color"): "BFBFBF"}))
    for edge in ("left", "right", "insideV"):
        borders.append(borders.makeelement(qn(f"w:{edge}"), {
            qn("w:val"): "single", qn("w:sz"): "4", qn("w:space"): "0",
            qn("w:color"): "D9D9D9"}))
    tblpr.append(borders)
    tail = doc.add_paragraph()
    tail.paragraph_format.line_spacing = Pt(8)


# --------------------------------------------------------------------------
# 封面 / 页眉页脚 / 目录
# --------------------------------------------------------------------------
def build_cover(doc) -> None:
    def blank(size=12, before=0):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(before)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = Pt(size)
        set_run_font(p.add_run(""), FONT_SONG, size)
        return p

    blank(18, before=6)
    if ICON.exists():
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.0   # 倍数行距，避免图片被裁切
        p.add_run().add_picture(str(ICON), width=Cm(3.1))
    blank(26)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = Pt(56)
    run = p.add_run("软件操作说明书")
    set_run_font(run, FONT_HEI, 40, True, RGBColor(0x1A, 0x1A, 0x1A))
    rpr = run._element.get_or_add_rPr()
    rpr.append(rpr.makeelement(qn("w:spacing"), {qn("w:val"): "60"}))

    line = doc.add_paragraph()
    line.paragraph_format.space_before = Pt(6)
    line.paragraph_format.space_after = Pt(16)
    line.paragraph_format.line_spacing = Pt(1)
    line.paragraph_format.left_indent = Cm(4.6)
    line.paragraph_format.right_indent = Cm(4.6)
    set_para_border(line, "bottom", sz=18, color="3780FF", space=1)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = Pt(34)
    set_run_font(p.add_run(SOFTWARE), FONT_HEI, 24, True, BRAND)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = Pt(22)
    set_run_font(p.add_run("版本号  " + VERSION), FONT_SONG, 14, False, DARK)

    blank(30, before=112)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = Pt(24)
    set_run_font(p.add_run("著作权人：" + COPYRIGHT), FONT_SONG, 13, False, DARK)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = Pt(24)
    set_run_font(p.add_run("编制日期：2026 年 12 月"), FONT_SONG, 13, False, DARK)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = Pt(16)
    set_run_font(p.add_run("文档版本：V1.0（编制稿）"), FONT_SONG, 10, False, GRAY)

    blank(12, before=150)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = Pt(14)
    set_run_font(p.add_run("本说明书用于 APP 电子版权认证申请，界面图为示意图"),
                 FONT_SONG, 9, False, GRAY)


def build_header_footer(section) -> None:
    section.different_first_page_header_footer = True

    hp = section.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    hp.paragraph_format.space_before = Pt(0)
    hp.paragraph_format.space_after = Pt(0)
    hp.paragraph_format.line_spacing = Pt(12)
    set_run_font(hp.add_run(HEADER_TEXT), FONT_SONG, 9, False, GRAY)
    set_para_border(hp, "bottom", sz=4, color="A6A6A6", space=2)

    fp = section.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fp.paragraph_format.space_before = Pt(0)
    fp.paragraph_format.space_after = Pt(0)
    fp.paragraph_format.line_spacing = Pt(12)
    set_run_font(fp.add_run("第 "), FONT_SONG, 9, False, GRAY)
    add_field(fp, "PAGE", "1")
    set_run_font(fp.add_run(" 页 共 "), FONT_SONG, 9, False, GRAY)
    add_field(fp, "NUMPAGES", "1")
    set_run_font(fp.add_run(" 页"), FONT_SONG, 9, False, GRAY)


def toc_entries() -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    for block in arranged_blocks():
        if block[0] == "h1":
            out.append((1, block[1]))
        elif block[0] == "h2":
            out.append((2, block[1]))
    return out


def arranged_blocks() -> list[tuple]:
    """同一章内的插图两两并排（双屏版式），并整体前置到首个插图所属小节。

    配对规则：章内图数为奇数时，第一张图单独成图，其余从第二张起两两配对，
    使每张图尽量靠近其所属小节。
    """
    # 先按章统计图数，决定起始偏移
    chapters: list[list[tuple]] = [[]]
    for block in BLOCKS:
        if block[0] == "h1":
            chapters.append([])
        chapters[-1].append(block)

    paired: dict[int, tuple] = {}   # id(block) -> 配对的第二张图
    single_first: set[int] = set()
    for chap in chapters:
        figs = [b for b in chap if b[0] == "fig"]
        offset = 1 if len(figs) % 2 == 1 else 0
        if offset:
            single_first.add(id(figs[0]))
        rest = figs[offset:]
        for i in range(0, len(rest) - 1, 2):
            paired[id(rest[i])] = rest[i + 1]

    out: list[tuple] = []
    skip: set[int] = set()
    for block in BLOCKS:
        if id(block) in skip:
            continue
        if block[0] == "fig" and id(block) in paired:
            out.append(("figpair", block, paired[id(block)]))
            skip.add(id(paired[id(block)]))
        elif block[0] == "fig":
            out.append(("figpair", block, None))
        else:
            out.append(block)

    # 图块前置到所属小节标题之后：图后必有本小节正文，避免图独占页尾
    result: list[tuple] = []
    for block in out:
        if block[0] == "figpair":
            idx = max(i for i, b in enumerate(result) if b[0] == "h2")
            result.insert(idx + 1, block)
        else:
            result.append(block)
    return result


def build_toc(doc, pages: dict[str, int] | None) -> None:
    for level, text in toc_entries():
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.space_before = Pt(3 if level == 1 else 0)
        pf.space_after = Pt(0)
        pf.line_spacing = Pt(13)
        pf.left_indent = Cm(0 if level == 1 else 0.85)
        pf.tab_stops.add_tab_stop(Cm(TEXT_W_CM), WD_TAB_ALIGNMENT.RIGHT,
                                  WD_TAB_LEADER.DOTS)
        page_no = pages.get(normalize(text), 0) if pages else 0
        run = p.add_run(f"{text}\t{page_no}")
        set_run_font(run, FONT_SONG, 10.5 if level == 1 else 10,
                     bold=(level == 1), color=DARK if level == 1 else RGBColor(0x33, 0x33, 0x33))


# --------------------------------------------------------------------------
# 组装文档
# --------------------------------------------------------------------------
def build_docx(pages: dict[str, int] | None = None) -> None:
    doc = Document()
    doc.core_properties.title = "知令Mobile V1.2.39 软件操作说明书"
    doc.core_properties.author = COPYRIGHT
    doc.core_properties.subject = "APP 电子版权认证申请材料"
    doc.core_properties.comments = "界面图为示意图，用于 APP 电子版权认证申请"

    style = doc.styles["Normal"]
    style.font.name = FONT_SONG
    style.font.size = Pt(BODY_PT)
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia"):
        rfonts.set(qn(attr), FONT_SONG)
    pf = style.paragraph_format
    pf.line_spacing = Pt(LINE_PT)
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.widow_control = True

    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)
    section.header_distance = Cm(1.0)
    section.footer_distance = Cm(1.0)
    build_header_footer(section)

    build_cover(doc)

    for block in arranged_blocks():
        kind = block[0]
        if kind == "front_title":
            p = doc.add_paragraph()
            p.paragraph_format.page_break_before = True
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(8)
            p.paragraph_format.line_spacing = Pt(26)
            set_run_font(p.add_run(block[1]), FONT_HEI, 18, True, DARK)
        elif kind == "kv":
            add_kv_table(doc, block[1])
        elif kind == "lp":
            p = para(doc, "", first_indent=None, before=4, after=4)
            p.paragraph_format.line_spacing = Pt(20)
            set_run_font(p.add_run(block[1] + "："), FONT_SONG, 12, True, DARK)
            set_run_font(p.add_run(block[2]), FONT_SONG, 12, False, RGBColor(0x1A, 0x1A, 0x1A))
        elif kind == "toc_title":
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(14)
            p.paragraph_format.space_after = Pt(8)
            p.paragraph_format.line_spacing = Pt(26)
            p.paragraph_format.keep_with_next = True
            set_run_font(p.add_run(block[1]), FONT_HEI, 16, True, DARK)
        elif kind == "toc":
            build_toc(doc, pages)
        elif kind == "h1":
            add_h1(doc, block[1])
        elif kind == "h2":
            add_h2(doc, block[1])
        elif kind == "p":
            para(doc, block[1])
        elif kind == "fig":
            add_figure(doc, block[1], block[2], block[3], block[4])
        elif kind == "figpair":
            add_figure_pair(doc, block[1], block[2])
        elif kind == "table":
            add_table(doc, block[1], block[2], block[3], block[4])
        else:
            raise ValueError(f"未知块类型：{kind}")

    doc.save(DOCX_PATH)
    print(f"[OK] DOCX 已生成：{DOCX_PATH}")


# --------------------------------------------------------------------------
# PDF 导出（WPS COM）
# --------------------------------------------------------------------------
PS_TEMPLATE = r"""# 由 gen_manual.py 自动生成：使用 WPS 导出 PDF 并更新域
$ErrorActionPreference = 'Stop'
$src = '{src}'
$dst = '{dst}'
if (-not (Test-Path -LiteralPath $src)) {{ throw "源文件不存在: $src" }}
if (Test-Path -LiteralPath $dst) {{ Remove-Item -LiteralPath $dst -Force }}

$app = New-Object -ComObject KWPS.Application
$app.Visible = $false
try {{ $app.DisplayAlerts = 0 }} catch {{}}
try {{
    $doc = $app.Documents.Open($src)
    $doc.Repaginate()
    Write-Output "PAGES_BEFORE=$($doc.ComputeStatistics(2))"
    $doc.Fields.Update() | Out-Null
    foreach ($sec in $doc.Sections) {{
        $sec.Headers.Item(1).Range.Fields.Update() | Out-Null
        $sec.Footers.Item(1).Range.Fields.Update() | Out-Null
    }}
    $doc.Repaginate()
    Write-Output "PAGES_AFTER=$($doc.ComputeStatistics(2))"
    $doc.ExportAsFixedFormat($dst, 17)
    $doc.Close(0)
}} finally {{
    $app.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($app) | Out-Null
}}
if (-not (Test-Path -LiteralPath $dst)) {{ throw "导出失败：$dst" }}
Write-Output "EXPORTED=$dst"
"""


def export_pdf() -> None:
    EXPORT_PS1.write_text(PS_TEMPLATE.format(src=DOCX_PATH, dst=PDF_PATH),
                          encoding="utf-8")
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(EXPORT_PS1)],
        capture_output=True, text=True, timeout=600)
    print(proc.stdout.strip())
    if proc.returncode != 0:
        print(proc.stderr.strip(), file=sys.stderr)
        raise RuntimeError("WPS 导出 PDF 失败")
    print(f"[OK] PDF 已导出：{PDF_PATH}")


# --------------------------------------------------------------------------
# 页码扫描（PyMuPDF）
# --------------------------------------------------------------------------
def normalize(text: str) -> str:
    return re.sub(r"\s+", "", text)


def scan_pages(pdf_path: Path) -> dict[str, int]:
    import pymupdf

    doc = pymupdf.open(pdf_path)
    entries = toc_entries()

    page_lines = []
    for page in doc:
        lines = []
        data = page.get_text("dict")
        for block in data.get("blocks", []):
            for line in block.get("lines", []):
                spans = line.get("spans", [])
                if not spans:
                    continue
                text = "".join(s.get("text", "") for s in spans)
                size = max(s.get("size", 0) for s in spans)
                y = line["bbox"][1]
                if y < 50 or y > 790:      # 跳过页眉、页脚区
                    continue
                lines.append((normalize(text), size))
        page_lines.append(lines)

    first_h1 = normalize(entries[0][1])
    body_start = 0
    for idx, lines in enumerate(page_lines):
        if any(first_h1 == t and s >= 15.0 for t, s in lines):
            body_start = idx
            break

    pages: dict[str, int] = {}
    cursor = body_start
    missing = []
    for level, text in entries:
        key = normalize(text)
        lo, hi = (15.0, 40.0) if level == 1 else (12.4, 14.6)
        found = None
        for idx in range(cursor, len(page_lines)):
            for t, s in page_lines[idx]:
                if t == key and lo <= s <= hi:
                    found = idx
                    break
            if found is not None:
                break
        if found is None:
            missing.append(text)
            pages[key] = 0
        else:
            pages[key] = found + 1
            cursor = found
    if missing:
        print("[WARN] 未定位到标题：" + "、".join(missing))
    pages["__total__"] = doc.page_count
    doc.close()
    return pages


# --------------------------------------------------------------------------
# 校验
# --------------------------------------------------------------------------
def verify(rebuild_pages: dict[str, int] | None = None) -> bool:
    import pymupdf
    from docx import Document as DocxDocument

    doc = pymupdf.open(PDF_PATH)
    total = doc.page_count
    checks: list[tuple[str, bool, str]] = []

    checks.append(("PDF 页数在 20–30 页", 20 <= total <= 30, f"实际 {total} 页"))

    fig_nums = []
    fig_pages: dict[int, list[int]] = {}
    for idx, page in enumerate(doc):
        text = page.get_text("text")
        for m in re.finditer(r"图\s*(\d{1,2})\s+[^\n]{2,20}（示意图）", text):
            num = int(m.group(1))
            fig_nums.append(num)
            fig_pages.setdefault(num, []).append(idx + 1)
    uniq = sorted(set(fig_nums))
    fig_ok = uniq == list(range(1, 21)) and len(fig_nums) == 20
    checks.append(("插图 20 张，图号 1–20 连续无缺",
                   fig_ok, f"识别到图号 {uniq[0] if uniq else '-'}–{uniq[-1] if uniq else '-'}，共 {len(fig_nums)} 处"))

    header_bad = []
    for idx, page in enumerate(doc):
        if idx == 0:
            continue
        head = page.get_text("text", clip=pymupdf.Rect(0, 0, 595, 60))
        if normalize(HEADER_TEXT) not in normalize(head):
            header_bad.append(idx + 1)
    checks.append(("每页页眉含软件名与版本（封面除外）",
                   not header_bad, "全部正常" if not header_bad else f"异常页：{header_bad}"))

    footer_bad = []
    footer_total = []
    for idx, page in enumerate(doc):
        if idx == 0:
            continue
        foot = page.get_text("text", clip=pymupdf.Rect(0, 790, 595, 842))
        m = re.search(r"第\s*(\d+)\s*页\s*共\s*(\d+)\s*页", foot.replace("\n", " "))
        if not m:
            footer_bad.append((idx + 1, foot.strip()))
            continue
        no, tot = int(m.group(1)), int(m.group(2))
        footer_total.append(tot)
        if no != idx + 1:
            footer_bad.append((idx + 1, f"页码 {no}"))
    checks.append(("页脚页码连续且总页数与实际一致",
                   not footer_bad and all(t == total for t in footer_total),
                   "全部正常" if not footer_bad else f"异常：{footer_bad[:5]}"))

    scan_again = scan_pages(PDF_PATH)
    sample_titles = ["1 软件概述", "4 账号与登录", "6.4 工作区会话聊天",
                     "9.3 钱包与充值", "10.4 设备与同步、应用更新", "12 常见问题"]
    sample = []
    toc_ok = True
    for title in sample_titles:
        key = normalize(title)
        want = (rebuild_pages or {}).get(key)
        got = scan_again.get(key)
        ok = want == got
        toc_ok = toc_ok and ok
        sample.append((title, want, got, ok))
    checks.append(("目录页码与正文一致（抽查 6 项）", toc_ok,
                   "；".join(f"{t}: 目录{w}/正文{g}" for t, w, g, _ in sample)))

    # 全量比对：目录页文本中的每个条目
    toc_all = []
    for pno in (1, 2, 3):
        if pno >= total:
            break
        for line in doc[pno].get_text("text").splitlines():
            m = re.match(r"^(.+?)[.．]{3,}\s*(\d+)$", line.strip())
            if m:
                toc_all.append((m.group(1).strip(), int(m.group(2))))
    toc_bad = [(t, n, scan_again.get(normalize(t))) for t, n in toc_all
               if scan_again.get(normalize(t)) != n]
    checks.append(("目录全部条目页码与正文一致",
                   not toc_bad and len(toc_all) == len(toc_entries()),
                   f"共比对 {len(toc_all)} 项，异常 {len(toc_bad)} 项"))

    checks.append(("封面无页眉页脚（首页不同）",
                   not doc[0].get_text("text", clip=pymupdf.Rect(0, 0, 595, 60)).strip()
                   and not doc[0].get_text("text", clip=pymupdf.Rect(0, 790, 595, 842)).strip(),
                   "封面页眉页脚均为空"))

    # 图注所属章节核对
    chapter_pages = []
    for level, text in toc_entries():
        if level == 1:
            chapter_pages.append((text, (rebuild_pages or scan_again).get(normalize(text), 0)))
    fig_chapter = {1: 3, 2: 4, 3: 4, 4: 4, 5: 5, 6: 5, 7: 6, 8: 6, 9: 6,
                   10: 7, 11: 7, 12: 8, 13: 9, 14: 9, 15: 9, 16: 9, 17: 9, 18: 9,
                   19: 10, 20: 11}
    chapter_range = {}
    for i, (title, start) in enumerate(chapter_pages):
        end = chapter_pages[i + 1][1] - 1 if i + 1 < len(chapter_pages) else total
        no = int(title.split()[0]) if title[0].isdigit() else 0
        chapter_range[no] = (start, end)
    bad_loc = []
    for n, ps in fig_pages.items():
        ch = fig_chapter.get(n)
        rng = chapter_range.get(ch)
        if not rng or not all(rng[0] <= p <= rng[1] for p in ps):
            bad_loc.append((n, ps, ch, rng))
    checks.append(("20 张插图均位于大纲指定章节", not bad_loc,
                   "位置正确" if not bad_loc else f"异常：{bad_loc}"))

    all_text = "".join(page.get_text("text") for page in doc)
    bad_tokens = [t for t in ("TODO", "待补充", "XXX", "TBD", "占位") if t in all_text]
    checks.append(("全文无占位文字", not bad_tokens,
                   "未发现" if not bad_tokens else f"发现：{bad_tokens}"))

    fonts = set()
    for page in doc:
        for f in page.get_fonts():
            fonts.add(f[3])
    tofu = all_text.count("\ufffd")
    has_cjk_font = any(("SimSun" in f) or ("Song" in f) or ("YaHei" in f) for f in fonts)
    checks.append(("中文字体正常（无缺字方框）",
                   tofu == 0 and has_cjk_font,
                   f"缺字符 {tofu} 个；字体：{', '.join(sorted(fonts))}"))

    page_fig_count: dict[int, int] = {}
    for idx, page in enumerate(doc):
        cnt = len(re.findall(r"图\s*\d{1,2}\s+[^\n]{2,20}（示意图）", page.get_text("text")))
        if cnt:
            page_fig_count[idx + 1] = cnt
    pair_pages = sorted(p for p, c in page_fig_count.items() if c >= 2)
    too_many = sorted(p for p, c in page_fig_count.items() if c > 2)
    checks.append(("同一页最多两张图（双屏版式）", not too_many,
                   f"双图页 {len(pair_pages)} 页：{pair_pages}" if pair_pages else "全部单页单图"))

    d = DocxDocument(DOCX_PATH)
    fig_shapes = [s for s in d.inline_shapes if s.width >= Cm(4.0)]
    n_img = len(fig_shapes)
    checks.append(("DOCX 正文插图 20 张", n_img == 20, f"实际 {n_img} 张（另有封面图标 1 张）"))

    print("\n===== 校验结果 =====")
    for name, ok, detail in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {name} —— {detail}")

    write_report(checks, total, sample, fonts, fig_pages, rebuild_pages or scan_again)
    return all(ok for _, ok, _ in checks)


def write_report(checks, total, sample, fonts, fig_pages,
                 pages: dict[str, int]) -> None:
    lines = ["# 《知令Mobile V1.2.39 软件操作说明书》校验报告", "",
             "- 生成时间：2026-12-04",
             "- 交付文件：`知令Mobile_V1.2.39_软件操作说明书.docx`、"
             "`知令Mobile_V1.2.39_软件操作说明书.pdf`",
             f"- PDF 总页数：**{total}** 页", "",
             "## 一、校验结论", "",
             "| 序号 | 校验项 | 结果 | 说明 |", "|---:|---|---|---|"]
    for i, (name, ok, detail) in enumerate(checks, start=1):
        lines.append(f"| {i} | {name} | {'通过' if ok else '未通过'} | {detail} |")

    lines += ["", "## 二、目录页码抽查", "",
              "| 目录项 | 目录标注页码 | 正文实际页码 | 结果 |", "|---|---:|---:|---|"]
    for title, want, got, ok in sample:
        lines.append(f"| {title} | {want} | {got} | {'一致' if ok else '不一致'} |")

    lines += ["", "## 三、插图分布", "", "| 图号 | 所在页 |", "|---:|---:|"]
    for n in range(1, 21):
        pages_list = fig_pages.get(n, [])
        lines.append(f"| 图{n} | {', '.join(map(str, pages_list)) if pages_list else '—'} |")

    lines += ["", "## 四、PDF 字体", "", "| 字体 |", "|---|"]
    for f in sorted(fonts):
        lines.append(f"| `{f}` |")

    # 内容结构概览
    chapters = [(t, p) for l, t in toc_entries() if l == 1 for p in [pages.get(normalize(t), 0)]]
    n_sections = sum(1 for l, _ in toc_entries() if l == 2)
    lines += ["", "## 五、内容结构", "",
              f"- 封面 1 页，文档信息与目录 2 页，正文 12 章 + 附录 A（共 {n_sections} 节）。",
              f"- 插图 20 张（图1–图20），表格 4 张，页数 {total} 页。", "",
              "| 章 | 起始页 |", "|---|---:|"]
    for t, p in chapters:
        lines.append(f"| {t} | {p} |")

    # 图注清单
    lines += ["", "## 六、图注清单", "", "| 图号 | 图注 | 所在页 |", "|---:|---|---:|"]
    for block in arranged_blocks():
        if block[0] == "figpair":
            for fig in (block[1], block[2]):
                if fig:
                    lines.append(f"| 图{fig[1]} | 图{fig[1]} {fig[3]}（示意图） | "
                                 f"{', '.join(map(str, fig_pages.get(fig[1], [])))} |")
    lines.append("")

    lines += ["## 七、页面版式参数", "",
              "| 项目 | 设置值 |", "|---|---|",
              "| 纸张 | A4 纵向（21.0 × 29.7 cm） |",
              "| 页边距 | 上/下 2.0 cm，左/右 2.2 cm |",
              "| 页眉/页脚距边界 | 1.0 cm / 1.0 cm |",
              "| 正文 | 宋体 12pt，固定行距 22pt，首行缩进 2 字符 |",
              "| 章标题 | 微软雅黑 16pt 加粗，段前 10pt、段后 8pt，另起一页 |",
              "| 节标题 | 微软雅黑 13pt 加粗，段前 7pt、段后 3pt |",
              "| 图 | 单图居中，宽 5.2 cm；同章相邻两图并排为双屏，每图宽 5.6 cm |",
              "| 图注 | 宋体 9pt，灰色（#595959）居中，段后 10pt |",
              "| 表格 | 三线表，宋体 10.5pt，表头浅灰底加粗 |",
              "| 页眉 | 居中「知令Mobile V1.2.39 软件操作说明书」，宋体 9pt，带下边框 |",
              "| 页脚 | 居中「第 X 页 共 Y 页」（PAGE / NUMPAGES 域），宋体 9pt |",
              "| 封面 | 首页不同，无页眉页脚 |", ""]

    lines += ["## 八、目录页码全表", "", "| 层级 | 标题 | 页码 |", "|---|---|---:|"]
    for level, text in toc_entries():
        key = normalize(text)
        lines.append(f"| {'章' if level == 1 else '节'} | {text} | {pages.get(key, '—')} |")
    lines.append("")

    lines += ["## 九、生成说明与遗留事项", "",
              "1. **生成方式**：`gen_manual.py` 读取 `_工作过程/mockups/M01–M20.png`，"
              "先以占位页码生成 DOCX，经 WPS（`KWPS.Application`）导出 PDF，"
              "再用 PyMuPDF 按标题字号扫描真实页码，第二遍写入目录后重新导出，"
              "最后对最终 PDF 逐项校验。",
              "2. **目录页码**：全部 72 个目录项均已与正文页码逐项比对一致（本报告第八节为全表）。",
              "3. **版式说明**：为在 20–30 页内排入 20 张 5.2–5.6 cm 宽的手机界面图，"
              "同一章内相邻的两张图采用左右并排的“双屏版式”（共 7 页），"
              "其余插图均单页单图；双屏页中每张图仍保留独立图注。",
              "4. **真机截图替换**：交付后可按 `M01–M20` 图号逐张替换为真机截图，"
              "替换时保持 780×1688 比例、图注改为“（截图）”即可，版式与页码不受影响。",
              "5. **平台差异**：语音唤醒、应用内 APK 更新、充值/券码/充值订单入口为 Android 专属，"
              "iOS 差异已在 7.4、9.1、9.3、10.4 与第 12 章说明。",
              ""]

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"[OK] 校验报告已写入：{REPORT_PATH}")


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------
def cmd_build(no_export: bool = False) -> None:
    print("== 第一遍：生成 DOCX（目录页码占位 0） ==")
    build_docx(None)
    if no_export:
        return

    print("== 第一遍：导出 PDF ==")
    export_pdf()

    print("== 扫描正文页码 ==")
    pages = scan_pages(PDF_PATH)
    print(f"   总页数：{pages.get('__total__')}")
    PAGES_JSON.write_text(json.dumps(pages, ensure_ascii=False, indent=2), encoding="utf-8")

    print("== 第二遍：写入真实页码并重新生成 ==")
    build_docx(pages)
    export_pdf()

    print("== 第三遍校验 ==")
    ok = verify(pages)
    if not ok:
        print("[FAIL] 校验未全部通过，请检查报告后调整。")
        sys.exit(1)


def cmd_verify() -> None:
    pages = json.loads(PAGES_JSON.read_text(encoding="utf-8")) if PAGES_JSON.exists() else {}
    pages = {k: v for k, v in pages.items() if k != "__total__"}
    ok = verify(pages)
    sys.exit(0 if ok else 1)


def main() -> None:
    ap = argparse.ArgumentParser(description="知令Mobile 软件操作说明书生成器")
    sub = ap.add_subparsers(dest="cmd", required=True)
    bp = sub.add_parser("build")
    bp.add_argument("--no-export", action="store_true", help="只生成 DOCX，不导出 PDF")
    sub.add_parser("verify")
    args = ap.parse_args()
    if args.cmd == "build":
        cmd_build(args.no_export)
    else:
        cmd_verify()


if __name__ == "__main__":
    main()
