"""Informes del conjunto de encuentros seleccionado en el explorador."""
from io import BytesIO
from math import isfinite

HEADERS = ["Encuentro", "Competición", "Local", "Empate", "Visita", "Confianza", "Datos", "Goles", "Árbitro"]
WIDTHS = [38, 25, 11, 11, 11, 14, 11, 10, 24]


def export(payload):
    kind = payload.get("format")
    rows = payload.get("rows")
    if kind not in {"pdf","xlsx"} or not isinstance(rows,list) or not 1 <= len(rows) <= 5000:
        raise ValueError("Informe no válido")
    caption = str(payload.get("day",""))[:24] + f"   /   {len(rows)} encuentros"
    data = []
    for row in rows:
        if not isinstance(row,list) or len(row) != len(HEADERS):
            raise ValueError("Faltan columnas")
        data.append([str(value or "—")[:100] if i in (0,1,8) else
                     value if type(value) in (int,float) and isfinite(value) else None
                     for i,value in enumerate(row)])
    buf = BytesIO()
    if kind == "xlsx":
        excel(buf, data, caption)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        pdf(buf, data, caption)
        mime = "application/pdf"
    return buf.getvalue(), mime, "Jornada."+kind


NOTE = "1X2 del motor principal. Confianza histórica y calidad de datos del candidato. Las celdas vacías indican falta de datos."


def excel(buf, data, caption):
    from xlsxwriter import Workbook
    with Workbook(buf, {"in_memory":True, "strings_to_formulas":False, "strings_to_urls":False}) as book:
        sheet = book.add_worksheet("Jornada")
        sheet.hide_gridlines(2)
        sheet.set_landscape()
        sheet.fit_to_pages(1,0)
        sheet.repeat_rows(0,3)
        sheet.freeze_panes(4,1)
        heading = book.add_format({"bold":True, "bg_color":"#13233D","font_color":"white","valign":"vcenter"})
        sheet.set_row(0,28)
        sheet.merge_range(0,0,0,8,"INFORME DE JORNADA    /    "+caption,heading)
        sheet.merge_range(1,0,1,8,NOTE)
        for col,width in enumerate(WIDTHS):
            sheet.set_column(col,col,width)
        sheet.write_row(3,0,HEADERS,heading)
        styles = {(n,fmt):book.add_format({"num_format":fmt,"bg_color":["#FFFFFF","#EDF4FA"][n]})
                  for n in [0,1] for fmt in ["General","0.0%","0.00"]}
        for index,row in enumerate(data,4):
            for i,x in enumerate(row):
                fmt = "0.0%" if 2<=i<=6 else "0.00" if i==7 else "General"
                sheet.write(index,i,x,styles[index%2,fmt])
        sheet.autofilter(3,0,3+len(data),8)
        sheet.conditional_format(4,2,3+len(data),4,{"type":"data_bar","bar_color":"#76CEDE","min_type":"num","max_type":"num","min_value":0,"max_value":1})


def pdf(buf, data, caption):
    from reportlab.lib.pagesizes import landscape, A4
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.utils import simpleSplit
    w,h = landscape(A4)
    doc = Canvas(buf,pagesize=(w,h))
    doc.setTitle("Análisis de jornada")
    widths = [184,125,54,54,54,62,54,51,133]

    def line(row, y, header=False):
        font = "Helvetica-Bold" if header else "Helvetica"
        doc.setFont(font,9)
        x = 35
        for i,(val,width) in enumerate(zip(row,widths)):
            if not header and 2<=i<=7:
                val = "—" if val is None else (f"{val:.1%}" if i!=7 else f"{val:.2f}").replace(".",",")
            text = str(val)
            lines = simpleSplit(text,font,9,width-5)
            for j,part in enumerate(lines[:2]):
                while part and doc.stringWidth(part,font,9)>width-5:
                    part=part[:-1]
                doc.drawString(x,y-j*10,part)
            x+=width

    for start in range(0,len(data),16):
        doc.setFillColorRGB(.07,.14,.24)
        doc.rect(0,h-61,w,61,fill=1,stroke=0)
        doc.setFillColorRGB(1,1,1)
        doc.setFont("Helvetica-Bold",18)
        doc.drawString(35,h-38,"Informe de jornada")
        doc.setFont("Helvetica",11)
        doc.drawRightString(w-35,h-36,caption)
        doc.setFillColorRGB(.05,.35,.48)
        line(HEADERS,h-84,True)
        for i,row in enumerate(data[start:start+16]):
            y = h-107-27*i
            if i%2==0:
                doc.setFillColorRGB(.93,.96,.98)
                doc.rect(29,y-15,w-58,26,fill=1,stroke=0)
            doc.setFillColorRGB(.07,.14,.24)
            line(row,y)
        doc.setFont("Helvetica",9)
        doc.drawString(35,30,NOTE)
        doc.drawRightString(w-35,30,str(start//16+1))
        doc.showPage()
    doc.save()
