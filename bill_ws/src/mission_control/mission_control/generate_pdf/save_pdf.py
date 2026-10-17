import datetime
import os

import pytz
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer


class SavePDF:
    def __init__(self, mission_name: str):
        self.mission_name = mission_name
        self.qna_log = []
        self.faces_log = []
        self.objects_log = []
        self.audio_log = []

        desired_timezone = pytz.timezone("America/Sao_Paulo")
        self.datetime_object = datetime.datetime.now(desired_timezone)
        self.timestamp = self.datetime_object.strftime("%Y%m%d_%H%M%S")

    def add_qna(self, question: str, answer: str):
        self.qna_log.append((question, answer))

    def add_face(self, name: str, image_path: str = None):
        self.faces_log.append((name, image_path))

    def add_object(self, name: str, image_path: str = None):
        print(f"O que é o Saved path do pdf: {image_path}")
        self.objects_log.append((name, image_path))

    def add_multimodal_audio(self, whisper_text: str, intent: str, db_mean: float, db_max: float):
        self.audio_log.append(
            {
                "text": whisper_text,
                "intent": intent,
                "db_mean": db_mean,
                "db_max": db_max,
            }
        )

    def generate_pdf(self):
        if not self.qna_log and not self.faces_log and not self.objects_log and not self.audio_log:
            print("No data to generate PDF.")
            return

        pdf_path = f"pdf_logs/{self.mission_name}"
        os.makedirs(pdf_path, exist_ok=True)

        file_name = os.path.join(pdf_path, f"log_{self.timestamp}.pdf")

        doc = SimpleDocTemplate(file_name, pagesize=A4)
        styles = getSampleStyleSheet()
        story = []

        story.append(Paragraph(f"Mission Log: {self.mission_name}", styles["Title"]))
        story.append(Spacer(1, 24))

        available_width = doc.width
        available_height = doc.height - 50

        if self.qna_log:
            story.append(Paragraph("Questions and Answers", styles["h2"]))
            story.append(Spacer(1, 12))
            for i, (question, answer) in enumerate(self.qna_log, start=1):
                story.append(Paragraph(f"<b>Question {i}:</b> {question}", styles["Normal"]))
                story.append(Paragraph(f"<b>Answer:</b> {answer}", styles["Normal"]))
                story.append(Spacer(1, 12))

        if self.faces_log:
            if story:
                story.append(PageBreak())

            story.append(Paragraph("Recognized Faces", styles["h2"]))
            story.append(Spacer(1, 24))

            unique_faces = list(dict.fromkeys(self.faces_log))

            for i, (name, image_path) in enumerate(unique_faces, start=1):
                if i > 1:
                    story.append(PageBreak())
                    story.append(Paragraph("Recognized Faces (cont.)", styles["h2"]))
                    story.append(Spacer(1, 24))

                story.append(Paragraph(f"<b>Recognition {i}:</b> {name}", styles["Normal"]))
                story.append(Spacer(1, 12))

                if image_path and os.path.exists(image_path):
                    try:
                        img_reader = ImageReader(image_path)
                        original_width, original_height = img_reader.getSize()
                        aspect_ratio = original_height / float(original_width)

                        display_width = available_width
                        display_height = aspect_ratio * display_width

                        if display_height > available_height:
                            display_height = available_height
                            display_width = display_height / aspect_ratio

                        img = Image(image_path, width=display_width, height=display_height)
                        story.append(img)
                    except Exception as e:
                        story.append(Paragraph(f"<i>Error loading image: {e}</i>", styles["Italic"]))
                elif image_path:
                    story.append(Paragraph(f"<i>Image not found at: {image_path}</i>", styles["Italic"]))

        if self.objects_log:
            if story:
                story.append(PageBreak())

            story.append(Paragraph("Recognized Objects", styles["h2"]))
            story.append(Spacer(1, 24))

            unique_object_names = sorted(list(set([obj[0] for obj in self.objects_log])))
            objects_text = ", ".join(unique_object_names)
            story.append(Paragraph(f"<b>Objects detected:</b> {objects_text}", styles["Normal"]))
            story.append(Spacer(1, 12))

            image_path = self.objects_log[0][1] if self.objects_log else None

            if image_path and os.path.exists(image_path):
                try:
                    img_reader = ImageReader(image_path)
                    original_width, original_height = img_reader.getSize()
                    aspect_ratio = original_height / float(original_width)

                    display_width = available_width
                    display_height = aspect_ratio * display_width

                    if display_height > available_height:
                        display_height = available_height
                        display_width = display_height / aspect_ratio

                    img = Image(image_path, width=display_width, height=display_height)
                    story.append(img)
                except Exception as e:
                    story.append(Paragraph(f"<i>Error loading image: {e}</i>", styles["Italic"]))
            elif image_path:
                story.append(Paragraph(f"<i>Image not found at: {image_path}</i>", styles["Italic"]))

        if self.audio_log:
            if story:
                story.append(PageBreak())

            story.append(Paragraph("Multimodal Audio Log", styles["h2"]))
            story.append(Spacer(1, 12))

            for i, entry in enumerate(self.audio_log, start=1):
                story.append(
                    Paragraph(f"<b>#{i}</b> | Text: {entry['text']} | Intent: {entry['intent']} " f"| dB Max: {entry['db_max']:.1f} dBFS | dB Mean: {entry['db_mean']:.1f} dBFS", styles["Normal"])
                )
                story.append(Spacer(1, 6))

        try:
            doc.build(story)
            print(f"PDF log generated successfully: {file_name}")
        except Exception as e:
            print(f"Error generating PDF: {e}")
