/**
 * The stylesheet of the Word-readable fiscal note (app/lib/fiscalNote.ts noteHtml): black on white, a printed page.
 * It lives here so the theme layer stays the only source of colours and fonts.
 */
export const FISCAL_NOTE_CSS =
  "body{font-family:'Times New Roman',serif;font-size:12pt;color:#000;background:#fff;margin:1in}h1{font-size:13pt;text-align:center;margin:0}h2{font-size:12pt;margin:14pt 0 2pt}p{margin:0 0 6pt}.by{text-align:center;font-size:10pt;margin:2pt 0 10pt}.id{display:flex;justify-content:space-between;font-weight:bold}table{border-collapse:collapse;width:100%;font-size:10.5pt;margin:6pt 0}th,td{border:1px solid #000;padding:3pt 5pt;text-align:left;vertical-align:top}caption{text-align:left;font-size:10.5pt;margin-bottom:3pt}.foot{font-size:10pt;margin-top:14pt}";
