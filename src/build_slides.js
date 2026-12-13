// Build the presentation. Needs Node with pptxgenjs, plus apply_theme.js from the pptx skill:
//   node src/build_slides.js <path to apply_theme.js> <output.pptx>
// Then src/finish_slides.py adds the Q2 interval lines and removes monthly ticks.
const path = require("path");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.argv[2]);
const OUT = process.argv[3];
const D = require(path.join(__dirname, "../presentation/slide_data.json"));

const THEME = {
  name: "Shelter 311", headFontFace: "Calibri", bodyFontFace: "Calibri",
  colors: { dk1: "14213D", lt1: "FFFFFF", dk2: "566072", lt2: "EEF2F7", accent1: "2A78D6", accent2: "EB6834",
    accent3: "B4BAC4", accent4: "1BAF7A", accent5: "EDA100", accent6: "6B4FA0", hlink: "2A78D6", folHlink: "566072" },
};
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5 in
pres.theme = { headFontFace: "Calibri", bodyFontFace: "Calibri" };
pres.title = "What 311 Misses: Tracking New York’s Shelter Surge";
pres.author = "Bilal Malik";
const C = pres.SchemeColor, GRID = "E2E6EC", BLUE = THEME.colors.accent1, GREY = THEME.colors.accent3;
const X0 = 0.6, W = 12.13;
const MONTHS = D.months.map((y, i) => `${"Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")[i % 12]} ${y}`);
// Year labels as text boxes under each January: apps disagree on how to thin out 70 axis labels.
const years = (s, cx, cw, cy, ch, L) => [0, 12, 24, 36, 48, 60].forEach((m) => s.addText(D.months[m], { isTextBox: true, margin: 0, x: cx + cw * (L.x + (L.w * (m + 0.5)) / MONTHS.length) - 0.4, y: cy + ch * (L.y + L.h) + 0.07, w: 0.8, h: 0.26, fontSize: 13, color: C.text2, align: "center", valign: "top", objectName: `Year ${D.months[m]}` }));

pres.defineSlideMaster({
  title: "Title", background: { color: THEME.colors.dk1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: X0, y: 0.95, w: 11, h: 1.7, fontSize: 48, bold: true, color: C.background1, align: "left", valign: "top", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "sub", type: "body", x: X0, y: 2.75, w: 9.6, h: 1.0, fontSize: 24, color: "CFD8E6", align: "left", valign: "top", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "who", type: "body", x: X0, y: 3.9, w: 9.6, h: 0.45, fontSize: 18, color: "CFD8E6", align: "left", valign: "top", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "Content", background: { color: THEME.colors.lt1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: X0, y: 0.4, w: W, h: 0.75, fontSize: 36, bold: true, color: C.text1, align: "left", valign: "middle", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "sub", type: "body", x: X0, y: 1.15, w: W, h: 0.45, fontSize: 20, color: C.text2, align: "left", valign: "middle", margin: 0 }, text: "" } },
  ],
});

pres.addSection({ title: "Talk" });
function content(title, sub, notes, sectionTitle = "Talk") {
  const s = pres.addSlide({ masterName: "Content", sectionTitle });
  s.addText(title, { placeholder: "title" });
  s.addText(sub, { placeholder: "sub" });
  s.addNotes(notes);
  return s;
}
const txt = (s, t, o) => s.addText(t, { isTextBox: true, margin: 0, color: C.text1, valign: "top", align: "left", ...o });
const axis = () => ({
  catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", catAxisLabelFontSize: 13, valAxisLabelFontSize: 13,
  catAxisLabelColor: THEME.colors.dk2, valAxisLabelColor: THEME.colors.dk2, valGridLine: { color: GRID, size: 0.75 },
  catGridLine: { style: "none" }, valAxisLineShow: false, showLegend: false, showTitle: false,
});

// ---------------------------------------------------------------- 1 title
{
  const s = pres.addSlide({ masterName: "Title", sectionTitle: "Talk" });
  s.addText("What 311 misses: tracking New York’s shelter surge", { placeholder: "title" });
  s.addText("311 shows the homelessness people report. It missed the biggest rise in shelter families since at least 2013.", { placeholder: "sub" });
  s.addText("Bilal Malik  |  DSAN 6000  |  December 2026", { placeholder: "who" });
  // Skyline: everyone in DHS shelters, monthly, Aug 2013 to Oct 2026 (real data)
  const v = D.total_since_2013, w = 13.333, h = 2.35, max = Math.max(...v);
  const pts = [{ x: 0, y: h, moveTo: true }, ...v.map((n, i) => ({ x: (i / (v.length - 1)) * w, y: h - (n / max) * (h - 0.05) })), { x: w, y: h }, { close: true }];
  s.addShape(pres.shapes.CUSTOM_GEOMETRY, { x: 0, y: 7.5 - h, w, h, points: pts, fill: { color: C.accent1 }, line: { color: THEME.colors.accent1, width: 0 }, objectName: "Shelter count silhouette", altText: "People in DHS shelters by month, August 2013 to October 2026" });
  s.addNotes("Hi, I’m Bilal. In New York, people use 311 to report problems to the city, including homelessness. I compared those reports with the number of people in homeless shelters, which is the blue shape here. I wanted to know: can 311 warn us before shelters fill up? The short answer is no, and I’ll show you why.");
}

// ---------------------------------------------------------------- 2 pipeline
{
  const s = content("From 23 million 311 requests to one research table", "Each stage is saved to S3, so any step can be rerun", 
    "I started with every 311 request since 2020. That’s 23 million requests, and about 500,000 are about homelessness. I stored them in S3 and used Spark to clean them and match them to the city’s 59 districts. I ended up with one small table showing each district’s 311 requests, evictions and people in shelter every month. The full Spark job takes about six minutes.");
  const steps = [["NYC Open Data", "311, evictions and\nshelter counts"], ["Raw files in S3", "83 monthly JSON files,\nabout 30 GB unzipped"], ["Spark + Iceberg", "4 workers clean the data\nand assign districts"], ["Research table", "59 districts × 83 months\n= 4,897 rows"]];
  const bw = 2.65, gap = (W - 4 * bw) / 3;
  steps.forEach(([h, b], i) => {
    const x = X0 + i * (bw + gap), on = i === 2;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 2.1, w: bw, h: 1.75, rectRadius: 0.1, fill: { color: on ? C.accent1 : C.background2 }, line: { color: on ? C.accent1 : C.background2, width: 0 }, objectName: `Step ${i + 1} box` });
    txt(s, h, { x: x + 0.2, y: 2.28, w: bw - 0.4, h: 0.4, fontSize: 20, bold: true, color: on ? C.background1 : C.text1, objectName: `Step ${i + 1} name` });
    txt(s, b, { x: x + 0.2, y: 2.78, w: bw - 0.35, h: 0.85, fontSize: 16, color: on ? C.background1 : C.text1, objectName: `Step ${i + 1} detail` });
    if (i < 3) s.addShape(pres.shapes.LINE, { x: x + bw + 0.08, y: 2.975, w: gap - 0.16, h: 0, line: { color: C.text2, width: 2, endArrowType: "triangle" }, objectName: `Arrow ${i + 1}` });
  });
  [["23.3M", "311 requests since 2020"], ["500K", "are about homelessness"], ["6.2 min", "for the full Spark load"], ["$0.30", "for all cluster runs"]].forEach(([n, l], i) => {
    const x = X0 + i * (bw + gap);
    txt(s, n, { x, y: 4.6, w: bw + 0.3, h: 0.95, fontSize: 54, bold: true, valign: "middle", objectName: `Stat ${i + 1}` });
    txt(s, l, { x, y: 5.6, w: bw + 0.3, h: 0.4, fontSize: 18, color: C.text2, objectName: `Stat ${i + 1} label` });
  });
}

// ---------------------------------------------------------------- 3 Spark
{
  const s = content("Spark: more machines beat more cores", "The same full load on three cluster setups", 
    "I learned two things from Spark. First, the number of machines matters more than the number of cores. With half the cores, the job was only a little slower. With half the machines, it went from six minutes to ten.\n\nSecond, my first run crashed. I tried to sort all 23 million rows to find duplicates, and the disks filled up. So instead, I loaded one month per task and only checked the ID numbers.");
  txt(s, "Whole job (seconds)", { x: X0, y: 1.95, w: 6, h: 0.35, fontSize: 16, bold: true });
  // Drawn as shapes, like slide 6's bars, so Google Slides keeps the labels and order.
  [["4 workers, 8 cores", 373], ["4 workers, 4 cores", 419], ["2 workers, 4 cores", 613]].forEach(([label, v], i) => {
    const y = 2.57 + i * 1.25, h = 0.86, w = (v / 613) * 3.95, color = i === 0 ? C.accent1 : C.accent3;
    txt(s, label, { x: X0, y, w: 1.75, h, fontSize: 16, valign: "middle", objectName: `Run ${i + 1} label` });
    s.addShape(pres.shapes.RECTANGLE, { x: 2.4, y, w, h, fill: { color }, line: { color, width: 0 }, objectName: `Run ${i + 1} bar` });
    txt(s, String(v), { x: 2.4 + w + 0.08, y, w: 0.6, h, fontSize: 18, bold: true, valign: "middle", objectName: `Run ${i + 1} value` });
  });
  txt(s, "My first run crashed", { x: 7.4, y: 1.95, w: 5.3, h: 0.35, fontSize: 16, bold: true });
  [["Problem", "Removing duplicates sorted all 23 million rows across the cluster and filled the workers’ disks."], ["Fix", "Each task appends its own month. Only request IDs are checked for duplicates."], ["Result", "Just 0.15 GB moved between machines, and no duplicates found."]].forEach(([h, b], i) => {
    const y = 2.45 + i * 1.28;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 7.4, y, w: 5.33, h: 1.13, rectRadius: 0.08, fill: { color: C.background2 }, line: { color: C.background2, width: 0 }, objectName: `${h} box` });
    txt(s, h, { x: 7.6, y, w: 1.15, h: 1.13, fontSize: 18, bold: true, valign: "middle", objectName: h });
    txt(s, b, { x: 8.75, y, w: 3.85, h: 1.13, fontSize: 16, valign: "middle", objectName: `${h} text` });
  });
}

// ---------------------------------------------------------------- 4 Q1 with dates
{
  const s = content("The shelter count nearly doubled in 27 months", "How did the shelter population change as asylum seekers arrived?", 
    "In just over two years, the shelter count went from 45,000 to 89,000 people. Most of that increase was families with children, the blue line.\n\nThe numbers mark important dates for asylum seekers. For example, number 3 is May 2023, when Title 42 ended. That was a pandemic rule that let border officials quickly turn migrants away, even if they wanted asylum. That month had the biggest jump in families in my data. I can’t prove these events caused the rise, but the timing gives us context.");
  const N = D.months.length, cx = X0 - 0.1, cy = 1.75, cw = 8.4, ch = 5.05, L = { x: 0.085, y: 0.15, w: 0.9, h: 0.75 }, YMAX = 100000;
  const px = (m) => cx + cw * (L.x + (L.w * (m + 0.5)) / N), py = (v) => cy + ch * (L.y + L.h * (1 - v / YMAX));
  const ev = [[2022, 8, 5, "Aug 2022", "First bus sent by Texas"], [2022, 10, 7, "Oct 2022", "City state of emergency"], [2023, 5, 11, "May 2023", "Title 42 border policy ends"], [2024, 1, 15, "Jan 2024", "Asylum seekers in shelter peak"], [2024, 6, 15, "June 2024", "New federal border limits"], [2025, 6, 24, "June 2025", "Roosevelt Hotel center closes"]];
  s.addChart(pres.charts.LINE, [{ name: "Everyone in DHS shelters", labels: MONTHS, values: D.total }, { name: "People in families with children", labels: MONTHS, values: D.fwc }], {
    ...axis(), x: cx, y: cy, w: cw, h: ch, layout: L, chartColors: [C.text1, C.accent1], lineSize: 2.5, lineDataSymbol: "none", valAxisMinVal: 0, valAxisMaxVal: YMAX, valAxisMajorUnit: 25000, valAxisLabelFormatCode: '[=0]0;#,"K"', catAxisLabelPos: "none",
    altText: "People in DHS shelters by month, January 2021 to October 2026, in total and in families with children", objectName: "Shelter count chart" });
  years(s, cx, cw, cy, ch, L);
  txt(s, "Everyone in shelter", { x: px(0), y: py(61500), w: 2.2, h: 0.3, fontSize: 14, bold: true, objectName: "Label total" });
  txt(s, "Families with children", { x: px(0), y: py(38500), w: 2.2, h: 0.3, fontSize: 14, bold: true, color: C.accent1, objectName: "Label families" });
  ev.forEach(([y, mo, d, date, label], i) => {
    const x = px((y - 2021) * 12 + mo - 1 + (d - 15) / 30), r = 0.28, top = cy + 0.14 + (i === 1 ? 0.32 : 0);
    s.addShape(pres.shapes.LINE, { x, y: top + r, w: 0, h: py(0) - top - r, line: { color: C.accent3, width: 1, dashType: "dash" }, objectName: `Event line ${i + 1}` });
    const dot = (xx, yy) => s.addText(String(i + 1), { shape: pres.shapes.OVAL, x: xx, y: yy, w: r, h: r, fill: { color: C.accent2 }, color: C.text1, fontSize: 12, bold: true, align: "center", valign: "middle", margin: 0, objectName: `Event ${i + 1}` });
    dot(x - r / 2, top);
    const ly = 2.0 + i * 0.78;
    dot(9.3, ly + 0.03);
    txt(s, [{ text: date, options: { bold: true, breakLine: true } }, { text: label }], { x: 9.72, y: ly, w: 3.05, h: 0.74, fontSize: 16, objectName: `Event ${i + 1} text` });
  });
}

// ---------------------------------------------------------------- 5 311 vs shelter
{
  const s = content("The surge barely shows up in 311", "Families filled the shelters, but 311 kept its usual summer pattern", 
    "This is my most interesting finding. The top line is people in shelter families, and the bottom line is 311 requests. From 2022 to 2023, families went up 73 percent, but 311 requests went down 8 percent. I think that’s because people report what they see, like someone sleeping on the street. They don’t see a family living in a shelter.");
  const cx = X0 - 0.1, cw = 8.4, L = { x: 0.085, y: 0.05, w: 0.9, h: 0.78 };
  const ch = (y, h, data, color, max, unit, fmt, alt) => { years(s, cx, cw, y, h, L); s.addChart(pres.charts.LINE, [{ name: alt, labels: MONTHS, values: data }], { ...axis(), x: cx, y, w: cw, h, layout: L, chartColors: [color], lineSize: 2.5, lineDataSymbol: "none", displayBlanksAs: "gap", valAxisMinVal: 0, valAxisMaxVal: max, valAxisMajorUnit: unit, valAxisLabelFormatCode: fmt, catAxisLabelPos: "none", altText: alt, objectName: alt }); };
  txt(s, "People in families with children, in shelter", { x: X0, y: 1.85, w: 8, h: 0.32, fontSize: 16, bold: true });
  ch(2.2, 2.2, D.fwc, C.accent1, 75000, 25000, '[=0]0;#,"K"', "People in families with children in shelter, by month");
  txt(s, "311 homelessness requests per month", { x: X0, y: 4.4, w: 8, h: 0.32, fontSize: 16, bold: true });
  ch(4.75, 2.1, D.sr311, C.accent2, 12000, 4000, '[=0]0;#,"K"', "311 homelessness requests, by month");
  const stat = (y, n, l, color) => {
    txt(s, n, { x: 9.5, y, w: 3.2, h: 0.95, fontSize: 60, bold: true, valign: "middle" });
    s.addShape(pres.shapes.OVAL, { x: 9.5, y: y + 1.07, w: 0.17, h: 0.17, fill: { color }, line: { color, width: 0 }, objectName: "Key dot" });
    txt(s, l, { x: 9.78, y: y + 0.98, w: 3.0, h: 0.35, fontSize: 18 });
  };
  stat(1.95, "+73%", "people in shelter families", C.accent1);
  stat(3.5, "−8%", "311 requests", C.accent2);
  txt(s, "Monthly average, 2022 to 2023", { x: 9.5, y: 4.95, w: 3.2, h: 0.3, fontSize: 14, color: C.text2 });
  txt(s, "Likely reason: people call 311 about homelessness they can see.", { x: 9.5, y: 5.55, w: 3.2, h: 1.0, fontSize: 18, bold: true });
}

// ---------------------------------------------------------------- 6 Q2 + Q3
{
  const s = content("Neither 311 nor evictions predicted what came next", "Can these signals warn us before the shelter count rises?", 
    "Next, I tested whether these signals could predict shelter numbers. On the left, I checked whether more evictions or 311 requests in a district led to more people in its shelters. All of these lines cross zero, so there’s no reliable link. The 311 result looked significant at first, but it disappeared when I removed two unusual months.\n\nOn the right, I forecast next month’s family count. A shorter bar is better. The recent trend and season worked best, and adding more data didn’t help.");
  const card = (x, w, h1, h2) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.85, w, h: 4.95, rectRadius: 0.08, fill: { color: C.background2 }, line: { color: C.background2, width: 0 }, objectName: "Card" });
    txt(s, [{ text: h1, options: { fontSize: 16, color: C.text2, breakLine: true } }, { text: h2, options: { fontSize: 22, bold: true } }], { x: x + 0.25, y: 1.98, w: w - 0.5, h: 0.75 });
  };
  card(X0, 6.3, "Do they lead a district’s shelter count?", "No reliable link");
  const lag = (x, title, q) => {
    txt(s, title, { x: x + 0.1, y: 2.95, w: 2.85, h: 0.3, fontSize: 14, bold: true });
    const k = Object.keys(q), f = (p) => k.map((i) => +q[i][p].toFixed(2));
    s.addChart(pres.charts.LINE, [{ name: "Estimate", labels: k, values: f("b") }], {
      ...axis(), x, y: 3.25, w: 2.95, h: 2.65, chartColors: [C.accent1], lineSize: 0, lineDataSymbol: "circle", lineDataSymbolSize: 9, valAxisMinVal: -15, valAxisMaxVal: 15, valAxisMajorUnit: 5, valAxisLabelFormatCode: "+0;−0;0", catAxisLabelPos: "low",
      showCatAxisTitle: true, catAxisTitle: "Months later", catAxisTitleFontSize: 13, catAxisTitleColor: THEME.colors.dk2, catAxisTitleFontFace: "+mn-lt", valGridLine: { color: "D5DBE4", size: 0.75 }, altText: `Estimated change in people in shelter 1 to 6 months later: ${title}`, objectName: `Q2 ${title}` });
  };
  lag(0.75, "Per 10 more evictions", D.q2.evictions);
  lag(3.8, "Per 100 more 311 requests", D.q2.homeless_311);
  txt(s, "Estimated change in people in shelter, with 95% intervals. The 311 link passed a first test (p = 0.001), but not without June–July 2021 (p = 0.52).", { x: X0 + 0.25, y: 6.0, w: 5.8, h: 0.65, fontSize: 14 });
  card(7.2, 5.53, "Do they improve next month’s forecast?", "No: the recent trend does best");
  txt(s, "Average forecast error (people)", { x: 7.45, y: 2.95, w: 5, h: 0.3, fontSize: 14, bold: true });
  // Drawn as shapes: Google Slides lost this bar chart's labels and order when converting it.
  [["Same as this month", "Same as this month"], ["Trend + season", "Recent trend + season"], ["+ evictions", "+ evictions"], ["+ 311", "+ 311 requests"], ["+ weather", "+ weather"], ["+ all three", "+ all three"]].forEach(([label, key], i) => {
    const y = 3.36 + i * 0.56, h = 0.41, v = Math.round(D.q3[key]), w = (v / 894) * 2.85, color = i === 1 ? C.accent1 : C.accent3;
    txt(s, label, { x: 7.3, y, w: 1.75, h, fontSize: 14, align: "right", valign: "middle", objectName: `Forecast ${i + 1} label` });
    s.addShape(pres.shapes.RECTANGLE, { x: 9.15, y, w, h, fill: { color }, line: { color, width: 0 }, objectName: `Forecast ${i + 1} bar` });
    txt(s, String(v), { x: 9.15 + w + 0.07, y, w: 0.5, h, fontSize: 14, bold: true, valign: "middle", objectName: `Forecast ${i + 1} value` });
  });
}

// ---------------------------------------------------------------- 7 what the data misses
{
  const s = content("The data misses the people it counts", "Two readings put these results in context", 
    "Two readings helped explain this. In Fadiman’s book, a refugee family and their doctors see the same illness in different ways. 311 is similar, because we only hear from the caller, not the homeless person. Blumenstock reminds us not to forget the people behind big data.\n\nMy data also can’t tell us where people came from, or who is an asylum seeker. Next, I’d like to add asylum-seeker arrivals to my forecast. Thank you!");
  const cards = [["Fadiman, The Spirit Catches You and You Fall Down (1997)", "A refugee family and their doctors saw the same illness in different ways", "In this project: a 311 request is the caller’s view, never the homeless person’s."], ["Blumenstock, Nature (2018)", "Big data shouldn’t lose sight of the people in it", "In this project: a 311 link looked strong, then fell apart when checked."]];
  cards.forEach(([a, m, p], i) => {
    const x = X0 + i * 6.19, w = 5.94;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.95, w, h: 2.65, rectRadius: 0.08, fill: { color: C.text1 }, line: { color: C.text1, width: 0 }, objectName: `Reading ${i + 1} box` });
    txt(s, a, { x: x + 0.3, y: 2.15, w: w - 0.6, h: 0.32, fontSize: 15, color: "CFD8E6" });
    txt(s, m, { x: x + 0.3, y: 2.5, w: w - 0.6, h: 0.95, fontSize: 24, bold: true, color: C.background1 });
    txt(s, p, { x: x + 0.3, y: 3.6, w: w - 0.6, h: 0.8, fontSize: 18, color: C.background1 });
  });
  const col = (x, h, items) => {
    txt(s, h, { x, y: 4.95, w: 5.6, h: 0.4, fontSize: 20, bold: true });
    s.addText(items.map((t, i) => ({ text: t, options: { bullet: { indent: 16 }, breakLine: i < items.length - 1, paraSpaceAfter: 6 } })), { isTextBox: true, x, y: 5.4, w: 5.75, h: 1.35, fontSize: 18, color: C.text1, margin: 0, valign: "top" });
  };
  col(X0, "Limits", ["Shelter location isn’t where people came from", "Can’t identify asylum seekers or refugees"]);
  col(X0 + 6.19, "Next", ["Add asylum-seeker arrivals to the forecast"]);
}

pres.writeFile({ fileName: OUT }).then(() => applyTheme(OUT, THEME)).then(() => console.log("wrote", OUT));
