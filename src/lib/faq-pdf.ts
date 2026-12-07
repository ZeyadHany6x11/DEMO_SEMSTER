import type { CourseFaq } from "./professor-faq";

/** Runs on demand in the browser; no credentials or server requests. */
export async function createFaqPdf(course: string, professor: string, rows: CourseFaq[]) {
  const { jsPDF } = await import("jspdf");
  const pdf = new jsPDF({ compress: false });
  const margin = 18;
  const width = 174;
  let y = 24;
  const write = (text: string, size: number, bold = false) => {
    pdf.setFont("helvetica", bold ? "bold" : "normal");
    pdf.setFontSize(size);
    const lines: string[] = pdf.splitTextToSize(text, width);
    for (const line of lines) {
      if (y > 270) { pdf.addPage(); y = 24; }
      pdf.text(line, margin, y);
      y += size * 0.48;
    }
    y += 3;
  };
  write("SEMSTER | Course questions & answers", 18, true);
  write(`${course} | ${professor}`, 11);
  write("Design prototype - anonymous sample questions, not official course guidance.", 9);
  rows.forEach((row, index) => {
    y += 5;
    write(`${index + 1}. ${row.question}`, 12, true);
    write(`${row.topic} | Asked ${row.asked} times | ${row.reviewed ? "Professor reviewed" : "Draft - needs review"}`, 9);
    write(`Answer: ${row.answer}`, 11);
  });
  const pages = pdf.getNumberOfPages();
  for (let page = 1; page <= pages; page++) {
    pdf.setPage(page);
    pdf.setFontSize(8);
    pdf.text(`SEMSTER - ${rows.length} questions | Page ${page} of ${pages}`, margin, 286);
  }
  return pdf;
}