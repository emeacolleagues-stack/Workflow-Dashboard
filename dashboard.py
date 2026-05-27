from datetime import date
from flask import Flask, request, render_template_string, redirect, url_for, send_file
import pandas as pd
import plotly.express as px
import plotly.io as pio
import os
import io

from workflow_runner import (
    load_admin_sheet,
    get_evening_report_path,
    get_morning_report_path,
    load_and_prepare_data,
    SLA_COL,
    CLIENT_NAME_COL,
    CASE_TYPE_COL,
)

app = Flask(__name__)

# ✅ SIMPLE LOGIN (Demo)
USERS = {
    "manager1": "1234",
    "admin": "admin"
}

SESSION = {"logged_in": False}

# ✅ BASE TEMPLATE (Dark UI + Auto Refresh)
BASE = """
<html>
<head>
<meta http-equiv="refresh" content="300">
<style>
body { background:#121212; color:#eee; font-family:Arial }
select, button { padding:5px; margin:5px }
.card { display:inline-block; padding:10px; border:1px solid #444; margin:5px }
</style>
</head>
<body>

<h2>Dashboard – {{today}}</h2>

<a href="/download">⬇ Download</a> |
<a href="/logout">Logout</a>

<hr>

CONTENT

</body>
</html>
"""

# ✅ LOGIN PAGE
LOGIN_HTML = """
<h2>Login</h2>
<form method="post">
<input name="username" placeholder="user">
<input name="password" type="password">
<button>Login</button>
</form>
"""

# ✅ DASHBOARD TEMPLATE
DASHBOARD = """

<form>
Manager:
<select name="manager" multiple size=3>
{% for x in managers %}
<option value="{{x}}">{{x}}</option>
{% endfor %}
</select>

Client:
<select name="client" multiple size=3>
{% for x in clients %}
<option value="{{x}}">{{x}}</option>
{% endfor %}
</select>

From: <input type="date" name="start">
To: <input type="date" name="end">

<button>Apply</button>
</form>

<div>
<div class="card">Total: {{total}}</div>
<div class="card">OOSLA: {{oosla}}</div>
<div class="card">SLA %: {{sla}}</div>
</div>

<div>{{chart1|safe}}</div>
<div>{{chart2|safe}}</div>

{{table|safe}}
"""

# ✅ HELPERS
def plot(fig):
    return pio.to_html(fig, full_html=False)

def compute_bucket(d):
    if d <= 1: return "0-1"
    elif d <= 3: return "2-3"
    else: return "3+"

def load_data():
    df_admin = load_admin_sheet()

    eve = get_evening_report_path()
    morn = get_morning_report_path()

    if os.path.exists(eve):
        path = eve
        label = "Evening"
    else:
        path = morn
        label = "Morning"

    df = load_and_prepare_data(path, df_admin)
    df[SLA_COL] = pd.to_numeric(df[SLA_COL], errors='coerce').fillna(0)
    df["bucket"] = df[SLA_COL].apply(compute_bucket)

    return df, label

# ✅ LOGIN
@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        u = request.form.get("username")
        p = request.form.get("password")

        if USERS.get(u) == p:
            SESSION["logged_in"] = True
            return redirect("/")
    return LOGIN_HTML

@app.route("/logout")
def logout():
    SESSION["logged_in"] = False
    return redirect("/login")

# ✅ DASHBOARD
@app.route("/")
def home():

    if not SESSION["logged_in"]:
        return redirect("/login")

    df, label = load_data()

    if df.empty:
        return "No data"

    # ✅ FILTERS
    ms = request.args.getlist("manager")
    cs = request.args.getlist("client")
    start = request.args.get("start")
    end = request.args.get("end")

    if ms:
        df = df[df["ManagerEmail"].isin(ms)]

    if cs:
        df = df[df[CLIENT_NAME_COL].isin(cs)]

    if start:
        df = df[df["CreatedDate"] >= start]

    if end:
        df = df[df["CreatedDate"] <= end]

    # ✅ KPIs
    total = len(df)
    oosla = len(df[df[SLA_COL] > 2])
    sla = round((1 - oosla/total)*100, 2) if total else 0

    # ✅ CHARTS (Clickable Filtering)
    fig1 = px.bar(df, x="ManagerEmail")
    fig2 = px.bar(df, x=CLIENT_NAME_COL)

    table = df.head(100).to_html()

    html = BASE.replace("CONTENT", DASHBOARD)

    return render_template_string(
        html,
        today=f"{date.today()} ({label})",

        managers=sorted(df["ManagerEmail"].unique()),
        clients=sorted(df[CLIENT_NAME_COL].unique()),

        total=total,
        oosla=oosla,
        sla=sla,

        chart1=plot(fig1),
        chart2=plot(fig2),

        table=table
    )

# ✅ DOWNLOAD
@app.route("/download")
def download():
    df, _ = load_data()

    output = io.BytesIO()
    df.to_excel(output, index=False)
    output.seek(0)

    return send_file(output, download_name="data.xlsx", as_attachment=True)

# ✅ RUN
if __name__ == "__main__":
    app.run(debug=True)
