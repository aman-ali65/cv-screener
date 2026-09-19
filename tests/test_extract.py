import os
import tempfile
import unittest

from extract import (
    _guess_name,
    estimate_cv_project_count,
    extract_cv,
    extract_cv_info,
    extract_education_tenure,
    read_file,
)


class TestExtract(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp_dir.cleanup()

    def _create_temp_file(self, filename, content):
        path = os.path.join(self.temp_dir.name, filename)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return path

    def test_profile_vs_repo_disambiguation_no_profile(self):
        """If only repository links (e.g., torvalds/linux) appear without a user profile link,
        prevent misattributing the org/owner as the candidate's GitHub handle."""
        cv_text = """
        John Doe
        Experience:
        Contributed to open source projects:
        https://github.com/torvalds/linux
        https://github.com/facebook/react
        Contact: john@example.com
        """
        path = self._create_temp_file("john_cv.txt", cv_text)
        res = extract_cv(path, "john_cv.txt")

        self.assertIsNone(res["github_username"])
        self.assertEqual(len(res["repo_links"]), 2)
        repo_keys = {(r["owner"], r["repo"]) for r in res["repo_links"]}
        self.assertIn(("torvalds", "linux"), repo_keys)
        self.assertIn(("facebook", "react"), repo_keys)

    def test_profile_vs_repo_disambiguation_with_profile(self):
        """When an explicit profile link is present, it is correctly identified as the username,
        even alongside repo links."""
        cv_text = """
        Alice Smith
        GitHub: https://github.com/AliceDev
        Projects:
        - https://github.com/AliceDev/portfolio
        - https://github.com/torvalds/linux
        Email: alice@example.com
        """
        path = self._create_temp_file("alice_cv.txt", cv_text)
        res = extract_cv(path, "alice_cv.txt")

        self.assertEqual(res["github_username"], "AliceDev")
        self.assertEqual(len(res["repo_links"]), 2)

    def test_profile_case_preservation(self):
        """The original casing of the GitHub username should be preserved."""
        cv_text = "Check out my profile at github.com/CoolDev99"
        path = self._create_temp_file("cv.txt", cv_text)
        res = extract_cv(path, "cv.txt")

        self.assertEqual(res["github_username"], "CoolDev99")

    def test_job_headline_name_guessing_ignores_titles(self):
        """Lines that are job titles (e.g., 'Full Stack Developer', 'Lead Engineer')
        must be skipped so they aren't erroneously chosen as the candidate name."""
        cv_text = """
        Full Stack Developer
        Senior Software Engineer
        Jane Doe
        jane.doe@example.com
        """
        guessed = _guess_name(cv_text, "resume.pdf")
        self.assertEqual(guessed, "Jane Doe")

    def test_job_headline_name_guessing_ignores_stop_words(self):
        """Headings like 'Curriculum Vitae', 'Resume', 'About Me' should be ignored."""
        cv_text = """
        CURRICULUM VITAE
        RESUME
        Bob Builder
        bob@builder.com
        """
        guessed = _guess_name(cv_text, "resume.pdf")
        self.assertEqual(guessed, "Bob Builder")

    def test_job_headline_name_guessing_all_caps_converted_to_title_case(self):
        """All-caps names should be converted to Title Case."""
        cv_text = """
        MARK ZUCKERBERG
        mark@meta.com
        """
        guessed = _guess_name(cv_text, "mark.pdf")
        self.assertEqual(guessed, "Mark Zuckerberg")

    def test_job_headline_fallback_to_filename(self):
        """If all lines in the header look like titles or stop words, fall back to cleaned filename."""
        cv_text = """
        Senior Full Stack Engineer
        Lead Architect
        Resume
        """
        guessed = _guess_name(cv_text, "sarah_connor_cv.pdf")
        self.assertEqual(guessed, "Sarah Connor")

    def test_phone_extraction_valid_formats(self):
        """Test extraction of various valid phone number formats (10 to 13 digits)."""
        samples = [
            ("Call me at +1 (555) 123-4567 for inquiries", "+1 (555) 123-4567"),
            ("Tel: 07123 456789", "07123 456789"),
            ("Mobile: +44 20 7946 0958", "+44 20 7946 0958"),
            ("Contact: 123-456-7890", "123-456-7890"),
        ]
        for text, expected in samples:
            with self.subTest(text=text):
                path = self._create_temp_file("cv_phone.txt", f"Name\n{text}\nemail@test.com")
                res = extract_cv(path, "cv_phone.txt")
                self.assertIsNotNone(res["phone"])
                # Extract digits to verify
                digits = "".join(c for c in res["phone"] if c.isdigit())
                expected_digits = "".join(c for c in expected if c.isdigit())
                self.assertEqual(digits, expected_digits)

    def test_phone_extraction_filters_academic_years(self):
        """Year ranges like '2020 2024' often match raw digit regexes but should be ignored."""
        cv_text = """
        Alice Wong
        Education:
        BSc Computer Science 2020 2024
        University of Technology
        Email: alice@example.com
        """
        path = self._create_temp_file("alice_edu.txt", cv_text)
        res = extract_cv(path, "alice_edu.txt")
        self.assertIsNone(res["phone"])

    def test_empty_file_handling(self):
        """An empty or whitespace-only file should be handled gracefully without exceptions."""
        path = self._create_temp_file("empty.txt", "")
        res = extract_cv(path, "empty.txt")
        self.assertEqual(res["text"], "")
        self.assertIsNone(res["github_username"])
        self.assertEqual(res["emails"], [])
        self.assertIsNone(res["phone"])
        self.assertEqual(res["repo_links"], [])
        self.assertEqual(res["name"], "Empty")

    def test_whitespace_file_handling(self):
        path = self._create_temp_file("spaces.txt", "   \n\n\t  \n  ")
        res = extract_cv(path, "spaces.txt")
        self.assertEqual(res["text"].strip(), "")
        self.assertIsNone(res["github_username"])
        self.assertEqual(res["emails"], [])
        self.assertIsNone(res["phone"])

    def test_profile_subpages_not_counted_as_repos(self):
        """Profile subpages like /repositories, /stars, or /followers should identify the profile user
        and not be added to cv_repo_links as repositories."""
        cv_text = """
        Dev User
        GitHub: https://github.com/DevUser/repositories
        """
        path = self._create_temp_file("dev_subpage.txt", cv_text)
        res = extract_cv(path, "dev_subpage.txt")
        self.assertEqual(res["github_username"], "DevUser")
        self.assertEqual(len(res["cv_repo_links"]), 0)

    def test_repo_citation_clean_names_and_deduplication(self):
        """Repositories with .git or trailing punctuation should be cleaned and deduplicated."""
        cv_text = """
        Check my repos:
        - https://github.com/myorg/awesome-tool.git
        - https://github.com/myorg/awesome-tool,
        - https://github.com/myorg/awesome-tool
        """
        path = self._create_temp_file("repos.txt", cv_text)
        res = extract_cv(path, "repos.txt")
        self.assertIsNone(res["github_username"])
        self.assertEqual(len(res["cv_repo_links"]), 1)
        self.assertEqual(res["cv_repo_links"][0], {"owner": "myorg", "repo": "awesome-tool"})

    def test_job_headlines_expanded(self):
        """Test extensive list of headlines and job titles are rejected as candidate names."""
        headlines = [
            "Full Stack Developer",
            "Senior Software Engineer",
            "Junior Backend Developer",
            "Data Scientist",
            "Intern",
            "Software Engineering Intern",
            "Lead DevOps Engineer",
            "Machine Learning Engineer",
            "CS Student",
        ]
        for title in headlines:
            with self.subTest(title=title):
                cv_text = f"{title}\nAlex Morgan\nalex@example.com"
                guessed = _guess_name(cv_text, "resume.pdf")
                self.assertEqual(guessed, "Alex Morgan")

    def test_phone_filters_student_ids_and_postal_codes(self):
        """Student IDs and postal codes should not be mistaken for phone numbers."""
        cv_text = """
        Student Name
        Student ID: 2021089201
        Roll No: 1910402931
        Address: San Francisco, CA 94103-1234
        Postal Code: 10001
        Email: student@univ.edu
        """
        path = self._create_temp_file("student.txt", cv_text)
        res = extract_cv(path, "student.txt")
        self.assertIsNone(res["phone"])

    def test_phone_prioritizes_contact_keywords_over_dates(self):
        """Lines with contact keywords (phone, tel, mob) take priority over date ranges elsewhere."""
        cv_text = """
        John Doe
        Education:
        B.S. in Software Engineering 2019 - 2023
        Contact:
        Tel: +1 (555) 345-6789
        Email: john.doe@email.com
        """
        path = self._create_temp_file("contact_prio.txt", cv_text)
        res = extract_cv(path, "contact_prio.txt")
        self.assertEqual(res["phone"], "+1 (555) 345-6789")

    def test_robustness_zero_byte_files(self):
        """Zero-byte files of any extension (.txt, .pdf, .docx) should return empty string without crash."""
        for ext in [".txt", ".pdf", ".docx"]:
            with self.subTest(ext=ext):
                path = os.path.join(self.temp_dir.name, f"zero{ext}")
                with open(path, "wb") as f:
                    pass
                text, links = read_file(path)
                self.assertEqual(text, "")
                self.assertEqual(links, [])

    def test_robustness_pymupdf_single_and_multi_page(self):
        """Single and multi-page PDFs with text and link annotations should extract cleanly."""
        import pymupdf
        # 1-page PDF
        pdf_path = os.path.join(self.temp_dir.name, "sample1.pdf")
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((50, 72), "Candidate One\nGitHub: github.com/CandOne")
        page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(50, 100, 200, 120), "uri": "https://github.com/CandOne"})
        doc.save(pdf_path)
        doc.close()

        res1 = extract_cv(pdf_path, "sample1.pdf")
        self.assertEqual(res1["github_username"], "CandOne")
        self.assertEqual(res1["name"], "Candidate One")

        # Multi-page PDF
        pdf_path2 = os.path.join(self.temp_dir.name, "sample2.pdf")
        doc2 = pymupdf.open()
        p1 = doc2.new_page()
        p1.insert_text((50, 72), "Candidate Two\nPage 1 Content")
        p2 = doc2.new_page()
        p2.insert_text((50, 72), "Page 2 Content\nPhone: +1 555 999 1111")
        doc2.save(pdf_path2)
        doc2.close()

        res2 = extract_cv(pdf_path2, "sample2.pdf")
        self.assertEqual(res2["name"], "Candidate Two")
        self.assertIn("Page 1 Content", res2["text"])
        self.assertIn("Page 2 Content", res2["text"])
        self.assertEqual(res2["phone"], "+1 555 999 1111")

    def test_robustness_docx_tables_and_empty_cells(self):
        """Word DOCX with tables, empty cells, and hyperlinks should extract without crashing."""
        import docx
        doc = docx.Document()
        doc.add_paragraph("Docx Candidate")
        table = doc.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "Skills"
        table.cell(0, 1).text = "Python, Flask"
        table.cell(1, 0).text = ""  # empty cell
        table.cell(1, 1).text = "GitHub: https://github.com/DocxUser"

        docx_path = os.path.join(self.temp_dir.name, "candidate.docx")
        doc.save(docx_path)

        res = extract_cv(docx_path, "candidate.docx")
        self.assertEqual(res["name"], "Docx Candidate")
        self.assertEqual(res["github_username"], "DocxUser")
        self.assertIn("Python, Flask", res["text"])

    def test_education_tenure_standard_range(self):
        cv_text = """
        John Doe
        Education
        FAST-NUCES
        Bachelor of Science in Computer Science
        2022 - 2026
        """
        tenure = extract_education_tenure(cv_text)
        self.assertEqual(tenure["start_year"], 2022)
        self.assertEqual(tenure["grad_year"], 2026)
        self.assertEqual(tenure["tenure_years"], 4)
        self.assertTrue(tenure["is_current_student"])
        self.assertEqual(tenure["degree_level"], "bachelor")
        self.assertIn("Bachelor of Science", tenure["raw_degree_text"])

    def test_education_tenure_ongoing(self):
        cv_text = """
        Jane Smith
        EDUCATION
        MIT
        Master of Science in Artificial Intelligence
        2023 - Present
        """
        tenure = extract_education_tenure(cv_text)
        self.assertEqual(tenure["start_year"], 2023)
        self.assertIsNone(tenure["grad_year"])
        self.assertEqual(tenure["tenure_years"], 3)
        self.assertTrue(tenure["is_current_student"])
        self.assertEqual(tenure["degree_level"], "master")

    def test_education_tenure_expected_graduation(self):
        cv_text = """
        Alex Turner
        Education
        Stanford University
        B.S. in Computer Science
        Expected Graduation: May 2026
        """
        tenure = extract_education_tenure(cv_text)
        self.assertEqual(tenure["grad_year"], 2026)
        self.assertEqual(tenure["start_year"], 2022)
        self.assertEqual(tenure["tenure_years"], 4)
        self.assertTrue(tenure["is_current_student"])
        self.assertEqual(tenure["degree_level"], "bachelor")

    def test_education_tenure_prioritizes_bachelor_over_high_school(self):
        cv_text = """
        Candidate Name
        EDUCATION
        High School Diploma
        Army Public School
        2018 - 2022

        B.Sc. Software Engineering
        National University
        2022 - 2026
        """
        tenure = extract_education_tenure(cv_text)
        self.assertEqual(tenure["degree_level"], "bachelor")
        self.assertEqual(tenure["start_year"], 2022)
        self.assertEqual(tenure["grad_year"], 2026)
        self.assertEqual(tenure["tenure_years"], 4)
        self.assertTrue(tenure["is_current_student"])

    def test_education_tenure_past_graduate(self):
        cv_text = """
        Alum Candidate
        Education:
        B.S. Computer Science, 2017 - 2021
        """
        tenure = extract_education_tenure(cv_text)
        self.assertEqual(tenure["start_year"], 2017)
        self.assertEqual(tenure["grad_year"], 2021)
        self.assertEqual(tenure["tenure_years"], 4)
        self.assertFalse(tenure["is_current_student"])

    def test_estimate_project_count_blocks_and_bullets(self):
        cv_text = """
        John Doe
        PROJECTS
        Smart Screener | Python, FastAPI
        - Built automated screening pipeline
        - Integrated GitHub API and caching

        Chat App | Node.js, Socket.io
        - Real-time chat rooms
        - End-to-end encryption

        Portfolio Website
        - Responsive frontend in React
        """
        count = estimate_cv_project_count(cv_text)
        self.assertEqual(count, 3)

    def test_estimate_project_count_bold_markdown(self):
        cv_text = """
        PERSONAL PROJECTS
        • **AI Resume Screener**: Evaluates CV text and GitHub commits.
        • **Kubernetes Microservices**: Managed containerized deployments.
        • **CLI Git Analyzer**: Interactive CLI for repository metrics.
        • **Weather App**: Forecast aggregator using OpenWeather API.
        """
        count = estimate_cv_project_count(cv_text)
        self.assertEqual(count, 4)

    def test_estimate_project_count_numbered(self):
        cv_text = """
        ACADEMIC PROJECTS
        1. Autonomous Drone Navigation System
        2. Distributed Key-Value Store with Raft
        """
        count = estimate_cv_project_count(cv_text)
        self.assertEqual(count, 2)

    def test_estimate_project_count_no_section(self):
        cv_text = """
        John Doe
        Education
        Stanford University
        Skills
        Python, Go, Docker
        """
        count = estimate_cv_project_count(cv_text)
        self.assertEqual(count, 0)

    def test_extract_cv_info_direct(self):
        cv_text = """
        Sarah Connor
        Email: sarah@skynet-defense.org
        Phone: +1 (555) 019-2834
        GitHub: github.com/sarahconnor

        EDUCATION
        MIT
        Bachelor of Science in EECS
        2022 - 2026

        PROJECTS
        1. Cyberdyne Scanner (Python, C++)
        2. Time Displacement Sandbox (Rust)
        """
        info = extract_cv_info(cv_text)
        self.assertEqual(info["name"], "Sarah Connor")
        self.assertEqual(info["email"], "sarah@skynet-defense.org")
        self.assertEqual(info["phone"], "+1 (555) 019-2834")
        self.assertEqual(info["github_username"], "sarahconnor")
        self.assertEqual(info["cv_project_count"], 2)
        self.assertEqual(info["education_tenure"]["degree_level"], "bachelor")
        self.assertEqual(info["education_tenure"]["start_year"], 2022)
        self.assertEqual(info["education_tenure"]["grad_year"], 2026)
        self.assertTrue(info["education_tenure"]["is_current_student"])


if __name__ == "__main__":
    unittest.main()

