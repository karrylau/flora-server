# -*- coding: utf-8 -*-
"""
把 FLoRA 平台采集的数据从 Docker 里的 MySQL 导出成一个 Excel 文件。
对数据库只读，不修改任何数据。

用法:
    python export_flora_data.py <部署目录> <docker.exe 路径> [--no-open]
"""
import datetime
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

DB = "flora_annotation"
CONTAINER = "flora-mysql"
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_ROOT_PASSWORD", "change_me_db_pass")  # 与 .env 里的 MYSQL_ROOT_PASSWORD 一致
TZ = datetime.timezone(datetime.timedelta(hours=8))  # 北京时间
OUT_DIR_NAME = "data_export"
CELL_LIMIT = 32000  # Excel 单元格上限是 32767 个字符
EPOCH_MS = re.compile(r"^\d{13}$")
BAD_XML_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")

# 不涉及学习者数据、不导出的表
EXCLUDED = {
    "flora_user": "后端接口账号表（含密码散列）",
    "flora_user_login_token": "后端登录令牌",
    "assistant_record": "AI 助手配置记录",
    "study_tool_config": "工具配置",
    "user_data_management": "数据管理配置",
}

# 学习者数据表及说明；没列到的表会自动排在最后
TABLES = [
    ("trace_data", "行为日志：学习者在页面上的每个操作事件（鼠标、滚轮、点击、开关工具等），已由后端打上动作标签"),
    ("trace_data_real_time_process", "实时学习过程识别结果：行为日志经过程识别模型处理后的记录，带过程标签"),
    ("user_start_time", "学习者开始任务的时刻（按用户、按课程各一条）"),
    ("user_chatgpt_log", "AI 对话记录：提问、回答、提问时间、AI 角色、学习者的评分"),
    ("user_chatgpt_topic", "AI 对话的话题信息（按表名推断）"),
    ("gpt_scaffold", "系统提供给学习者的 GenAI 支架记录：提示内容、发送时间、学习者的评分"),
    ("scaffold", "支架记录（按表名推断）"),
    ("planner", "学习者在计划工具里写的内容"),
    ("essay", "学习者写的文章（各次保存的版本）"),
    ("annotation", "学习者做的批注和高亮"),
    ("whole_page_annotation", "整页批注（按表名推断）"),
    ("deleted_annotation", "被删除的批注"),
    ("essay_product_goal", "作文成品目标（按表名推断）"),
    ("dictionary_log", "词典查询记录"),
    ("rule_base_check_grammar", "语法检查记录"),
    ("rule_base_writing_checklist", "写作清单检查记录"),
    ("rule_base_originality", "原创性检查记录"),
    ("rule_base_integration_and_elaboration", "整合与阐述检查记录"),
    ("popup_questionnaire", "弹出问卷的作答"),
    ("quiz_confidence_rating", "测验信心评分"),
    ("quiz_meta_judgements", "测验元判断"),
    ("user_teacher_log", "师生对话记录"),
    ("thread_record", "对话线程记录（按表名推断）"),
    ("consultation_table_log", "咨询表记录（按表名推断）"),
    ("medical_consult_result", "咨询结果（按表名推断）"),
    ("dialogue_fairness_label", "对话公平性标注（按表名推断）"),
]

# 行为日志表的字段说明
TRACE_FIELDS = [
    ("id", "记录编号"),
    ("user_id", "学习者在 Moodle 里的用户编号"),
    ("save_time", "记录时间，13 位毫秒时间戳；右边 *_readable 列是换算后的北京时间"),
    ("username", "学习者的 Moodle 用户名"),
    ("firstname", "名字"),
    ("lastname", "姓氏"),
    ("url", "事件发生时所在的页面地址"),
    ("course_id", "课程编号（Moodle 的课程 id）"),
    ("source", "事件来自哪里。实测取值：EXTRA 页面上的鼠标、滚轮、窗口显示状态；PAGE 进入或离开页面；TIMER 任务计时器；OFF_TASK 脱离任务检测；CHATGPT_MULTI_AGENTS_SINGLE_WINDOW 多智能体聊天工具；PROCESS_VISUAL 学习过程可视化工具；ESSAY_PRODUCT 作文成品工具"),
    ("page_event", "页面层面的事件类型。实测取值：MOUSE_MOVE 鼠标移动；MOUSE_WHEEL 滚轮；MOUSE_CLICK 点击；MOUSE_SELECT_TEXT 选中文字；VISIBILITY_SHOW / VISIBILITY_HIDDEN 页面变为可见 / 不可见；NO_PAGE_EVENT 没有页面事件"),
    ("instant_event", "即时事件。NO_INSTANT_EVENT 表示没有即时事件；其余如 OPEN / CLOSE 打开或关闭工具，LEAVE_PAGE 离开页面，CHANGE_PAGE_CLICK_... 点击翻页，BODY_CLICK_... 点击正文，SELECT_TEXT_READING 选中阅读文字，ESSAY_TASK_START 开始写作任务，SUBMIT_QUESTION 提交问题等"),
    ("target_object", "操作对象，即被操作的页面元素（如段落 P、DIV#page）；没有则为 - 或 NO_TARGET_OBJECT"),
    ("action_label", "后端打的一级动作标签。实测取值：READING 阅读；NAVIGATION 导航；START 开始任务；OFF_TASK 脱离任务；PROCESS_VISUAL 查看过程可视化；ESSAY_PRODUCT 查看作文成品；CHATGPT 向 AI 提问"),
    ("sub_action_label", "二级动作标签，如 RELEVANT_READING 首次阅读相关内容；RELEVANT_REREADING 重读；PAGE_NAVIGATION 翻页；TABLE_OF_CONTENT 目录；START_TASK 开始任务；ASK_MULTI_AGENTS 向多智能体提问"),
    ("detailed_action_label", "三级动作标签（本机实测数据里为空）"),
    ("model_type", "给记录打标签所用的分类模型名称。实测取值：copes 和 maria"),
    ("process_label", "识别出的学习过程标签（如 LCR2）；本机实测的行为日志里为空，过程标签主要在实时过程表里"),
    ("screen_x / screen_y", "事件位置相对屏幕的坐标；没有坐标时是 NO_SCREEN_X、NO_SCREEN_Y 这样的占位值"),
    ("client_x / client_y", "事件位置相对浏览器窗口的坐标；没有坐标时是 NO_CLIENT_X、NO_CLIENT_Y 这样的占位值"),
    ("window_inner_width / window_inner_height", "浏览器窗口内部的宽和高（像素）"),
    ("screen_width / screen_height", "屏幕的宽和高（像素）"),
    ("event_value", "事件的附加内容，格式为 键:::值。如 PAGE_STAY_TIME_LENGTH:::93532 表示在页面停留 93532 毫秒；AGENT_NAME:::...:::QUESTION:::... 是向 AI 提问的内容"),
]


def say(message):
    print(message)


def run_mysql(docker, sql):
    env = dict(os.environ, MYSQL_PWD=MYSQL_PASSWORD)
    cmd = [docker, "exec", "-e", "MYSQL_PWD", CONTAINER, "mysql", "-u" + MYSQL_USER,
           "--default-character-set=utf8mb4", "--xml", "-N", "-e", sql]
    proc = subprocess.run(cmd, capture_output=True, env=env, timeout=900)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode("utf-8", "replace").strip()[:600])
    return proc.stdout.decode("utf-8", "replace")


def parse_rows(xml_text):
    root = ET.fromstring(BAD_XML_CHARS.sub("", xml_text))
    rows = []
    for row in root.iter("row"):
        values = {}
        for field in row:
            is_null = any(k.endswith("}nil") and v == "true" for k, v in field.attrib.items())
            values[field.attrib.get("name")] = None if is_null else (field.text or "")
        rows.append(values)
    return rows


def table_columns(docker, table):
    xml = run_mysql(docker, "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
                            "WHERE TABLE_SCHEMA='%s' AND TABLE_NAME='%s' ORDER BY ORDINAL_POSITION" % (DB, table))
    return [list(r.values())[0] for r in parse_rows(xml)]


def readable_ms(value):
    if value is None or str(value) == "":
        return None
    return datetime.datetime.fromtimestamp(int(str(value)) / 1000, TZ).strftime("%Y-%m-%d %H:%M:%S")


def limit_cell(value):
    if isinstance(value, str) and len(value) > CELL_LIMIT:
        return value[:CELL_LIMIT] + " ...[内容过长已截断]"
    return value


def build_frame(rows, columns):
    data = [[limit_cell(row.get(c)) for c in columns] for row in rows]
    frame = pd.DataFrame(data, columns=columns)
    # 13 位毫秒时间戳的字段，右边加一列北京时间
    result = pd.DataFrame(index=frame.index)
    for col in frame.columns:
        result[col] = frame[col]
        values = [v for v in frame[col] if v is not None and str(v) != ""]
        if values and all(EPOCH_MS.match(str(v)) for v in values):
            result[col + "_readable"] = [readable_ms(v) for v in frame[col]]
    return result


def display_width(text):
    return sum(2 if ord(ch) > 127 else 1 for ch in text)


def style_data_sheet(ws, frame):
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="DDEBF7")
        cell.alignment = Alignment(vertical="center")
    ws.freeze_panes = "A2"
    if ws.max_row > 1:
        ws.auto_filter.ref = ws.dimensions
    for idx, col in enumerate(frame.columns, start=1):
        width = display_width(str(col))
        for value in frame[col].head(300):
            if value is not None:
                width = max(width, min(display_width(str(value).split("\n")[0]), 56))
        ws.column_dimensions[get_column_letter(idx)].width = min(max(width + 3, 9), 60)


def style_text_sheet(ws):
    widths = {"A": 26, "B": 40, "C": 100}
    for name, width in widths.items():
        ws.column_dimensions[name].width = width
    for row in ws.iter_rows():
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="DDEBF7")
    ws.freeze_panes = "A2"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) < 2:
        say("用法: python export_flora_data.py <部署目录> <docker.exe 路径> [--no-open]")
        return 1
    deploy_dir, docker = args[0], args[1]
    open_after = "--no-open" not in sys.argv[1:]

    say("[1/3] 连接数据库，读取表清单 ...")
    try:
        found = parse_rows(run_mysql(
            docker, "SELECT TABLE_NAME, IFNULL(TABLE_ROWS,0) AS APPROX_ROWS FROM information_schema.TABLES "
                    "WHERE TABLE_SCHEMA='%s' ORDER BY TABLE_NAME" % DB))
    except Exception as exc:
        say("[错误] 连不上数据库，请先双击 start_flora.bat 启动平台再导出。")
        say("        " + str(exc))
        return 1

    present = [list(r.values())[0] for r in found]
    wanted = [t for t, _ in TABLES if t in present]
    others = [t for t in present if t not in dict(TABLES) and t not in EXCLUDED and not t.startswith("config_")]
    order = wanted + others
    description = dict(TABLES)

    frames, info_rows = [], []
    say("[2/3] 读取 %d 张表 ..." % len(order))
    for index, table in enumerate(order, start=1):
        try:
            columns = table_columns(docker, table)
            rows = parse_rows(run_mysql(docker, "SELECT * FROM `%s`.`%s`" % (DB, table)))
        except Exception as exc:
            say("   跳过 %s：%s" % (table, str(exc)[:200]))
            continue
        if not rows:
            frame = pd.DataFrame(columns=columns)
        else:
            names = list(rows[0].keys())
            frame = build_frame(rows, names if names == columns else names)
        frames.append((table, frame))
        say("   %-42s %6d 行" % (table, len(frame)))

    out_dir = os.path.join(deploy_dir, OUT_DIR_NAME)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "flora_data_%s.xlsx" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))

    say("[3/3] 写入 Excel ...")
    sheet_names = {}
    for index, (table, _) in enumerate(frames, start=1):
        sheet_names[table] = ("%02d_%s" % (index, table))[:31]

    info_rows.append(("总览", "导出时间", datetime.datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")))
    info_rows.append(("总览", "数据来源", "Docker 容器 %s 里的 %s 库；导出只读取、不修改数据库" % (CONTAINER, DB)))
    info_rows.append(("总览", "时间字段", "形如 1797154095922 的 13 位数字是毫秒时间戳；每个这样的字段右边都加了一列 _readable，是换算后的北京时间"))
    info_rows.append(("总览", "空表", "只有表头、没有数据的表，说明还没有采集到这一类数据"))
    info_rows.append(("总览", "注意", "目前库里的数据都是 admin 账号（user_id = 2）的本机测试数据，做分析前请先排除或清库"))
    info_rows.append(("总览", "未导出", "配置表（config_ 开头）、后端接口账号表（含密码散列）、登录令牌表等不涉及学习者数据，未导出"))
    info_rows.append(("总览", "缺项", "写作过程的时间点快照因本机缺少 essay_at_time_point 表不会被保存，所以这里没有"))
    for table, frame in frames:
        info_rows.append(("数据表", "%s = %s" % (sheet_names[table], table),
                          "%s（%d 行）" % (description.get(table, "未整理说明"), len(frame))))
    for name, note in TRACE_FIELDS:
        info_rows.append(("字段: trace_data", name, note))

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        text = pd.DataFrame(info_rows, columns=["类别", "名称", "说明"])
        text.to_excel(writer, sheet_name="说明", index=False)
        style_text_sheet(writer.sheets["说明"])
        for table, frame in frames:
            frame.to_excel(writer, sheet_name=sheet_names[table], index=False)
            style_data_sheet(writer.sheets[sheet_names[table]], frame)

    say("")
    say("导出完成：" + path)
    if open_after:
        os.startfile(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
