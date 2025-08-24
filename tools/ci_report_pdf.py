from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, ListFlowable, ListItem
from reportlab.lib import colors
import re

def markdown_to_pdf(markdown_text: str, output_file: str):
    """
    Convert CI Alert Markdown content into an executive-style PDF report.
    
    Args:
        markdown_text (str): Markdown text with Subject, Summary, Key Findings, Strategic Impact, Implications & Next Steps
        output_file (str): Path to save the PDF
    """
    # Create document
    doc = SimpleDocTemplate(output_file, pagesize=LETTER,
                            rightMargin=40, leftMargin=40,
                            topMargin=60, bottomMargin=40)

    # Styles
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name='Heading1Custom', fontSize=16, leading=20, spaceAfter=10,
                              alignment=1, textColor=colors.HexColor("#0B5394"), bold=True))
    styles.add(ParagraphStyle(name='Heading2Custom', fontSize=13, leading=16,
                              spaceBefore=14, spaceAfter=6, textColor=colors.HexColor("#134F5C")))
    styles.add(ParagraphStyle(name='BodyCustom', fontSize=11, leading=14, spaceAfter=10))
    
    # Extract sections from markdown
    sections = {
        "Subject": re.search(r"\*\*Subject\*\*:\s*(.*)", markdown_text),
        "Summary": re.search(r"\*\*Summary\*\*:(.*?)\*\*Key Findings\*\*", markdown_text, re.S),
        "Key Findings": re.search(r"\*\*Key Findings\*\*:(.*?)\*\*Strategic Impact\*\*", markdown_text, re.S),
        "Strategic Impact": re.search(r"\*\*Strategic Impact\*\*:(.*?)\*\*Implications & Next Steps\*\*", markdown_text, re.S),
        "Implications & Next Steps": re.search(r"\*\*Implications & Next Steps\*\*:(.*)", markdown_text, re.S),
    }

    # Content list
    content = []
    content.append(Paragraph("Competitive Intelligence Alert Report", styles['Heading1Custom']))
    content.append(Spacer(1, 14))

    # Subject
    if sections["Subject"]:
        content.append(Paragraph(f"<b>Subject:</b> {sections['Subject'].group(1).strip()}", styles['Heading2Custom']))

    # Summary
    if sections["Summary"]:
        content.append(Paragraph("<b>Summary</b>", styles['Heading2Custom']))
        content.append(Spacer(1, 6))
        content.append(Paragraph(sections["Summary"].group(1).strip(), styles['BodyCustom']))

    # Key Findings
    if sections["Key Findings"]:
        content.append(Paragraph("<b>Key Findings</b>", styles['Heading2Custom']))
        findings = [line.strip("- ").strip() for line in sections["Key Findings"].group(1).split("\n") if line.strip()]
        content.append(ListFlowable([ListItem(Paragraph(f, styles['BodyCustom'])) for f in findings],
                                    bulletType='bullet', leftIndent=20))

    # Strategic Impact
    if sections["Strategic Impact"]:
        content.append(Paragraph("<b>Strategic Impact</b>", styles['Heading2Custom']))
        content.append(Spacer(1, 6))
        content.append(Paragraph(sections["Strategic Impact"].group(1).strip(), styles['BodyCustom']))

    # Implications & Next Steps
    if sections["Implications & Next Steps"]:
        content.append(Paragraph("<b>Implications & Next Steps</b>", styles['Heading2Custom']))
        steps = [line.strip("- ").strip() for line in sections["Implications & Next Steps"].group(1).split("\n") if line.strip()]
        content.append(ListFlowable([ListItem(Paragraph(s, styles['BodyCustom'])) for s in steps],
                                    bulletType='bullet', leftIndent=20))

    # Build PDF
    doc.build(content)
    print(f"PDF saved at: {output_file}")


# ---------------- Example Usage ----------------
markdown_text = """
**Subject**: [CI Alert]: FDA Approves Tonmya, First New Fibromyalgia Therapy in 15 Years

**Summary**:  
Tonmya (cyclobenzaprine HCl sublingual tablets) has received FDA approval, marking a significant advancement in fibromyalgia treatment. This first-in-class therapy targets disrupted sleep, offering improved safety and tolerability compared to existing treatments. With promising clinical trial results and a projected market growth to $4.4 billion by 2034, Tonix Pharmaceuticals is poised to capitalize on this opportunity while expanding its pipeline into PTSD and Long COVID.

**Key Findings**:  
- Tonmya is the first new fibromyalgia therapy approved in over 15 years, addressing a significant unmet medical need.  
- The sublingual formulation enhances safety and tolerability, reducing adverse effects associated with traditional cyclobenzaprine.  
- **Tonmya's clinical trials demonstrated significant reductions in pain and fatigue, positioning it to capture a substantial market share.**  
- The fibromyalgia market is projected to grow at a 4.3% CAGR, reaching $4.4 billion by 2034.  
- Tonix Pharmaceuticals holds patents for Tonmya until 2044, ensuring market exclusivity.  
- The company plans to expand its pipeline into PTSD and Long COVID, diversifying its revenue streams.  

**Strategic Impact**:  
Tonmya's approval represents a pivotal moment for Tonix Pharmaceuticals, potentially reshaping the fibromyalgia treatment landscape. **The drug's unique mechanism targeting sleep disturbances may redefine standard care, creating a competitive advantage over existing therapies.**  

**Implications & Next Steps**:  
- INOVIS should monitor Tonix's commercialization strategy and market entry effectiveness post-launch.  
- Clients should evaluate their positioning against Tonmya and consider adjustments to their product offerings in the chronic pain space.  
- What strategies can be implemented to leverage Tonmya's market entry for competitive advantage?  
"""

# Generate PDF
#markdown_to_pdf(markdown_text, "data/CI_Alert_Report_Function.pdf")

