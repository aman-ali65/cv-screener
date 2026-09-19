import unittest
import extract
import analyzer
import db

class TestAcademicTenureAndAnomalies(unittest.TestCase):
    def test_tenure_standard_range(self):
        cv_text = 'John Doe\nEducation\nUniversity of Science\nBachelor of Science in Computer Science\n2022 - 2026'
        res = extract.extract_education_tenure(cv_text)
        self.assertEqual(res['start_year'], 2022)
        self.assertEqual(res['grad_year'], 2026)
        self.assertEqual(res['tenure_years'], 4)
        self.assertTrue(res['is_current_student'])
        self.assertEqual(res['degree_level'], 'bachelor')

    def test_tenure_ongoing(self):
        cv_text = 'Alice Smith\nEducation\nMIT\nMaster of Science in AI\n2023 - Present'
        res = extract.extract_education_tenure(cv_text)
        self.assertEqual(res['start_year'], 2023)
        self.assertIsNone(res['grad_year'])
        self.assertEqual(res['tenure_years'], 3)
        self.assertTrue(res['is_current_student'])
        self.assertEqual(res['degree_level'], 'master')

    def test_tenure_expected_graduation(self):
        cv_text = 'Bob Lee\nEducation\nStanford University\nB.S. in Software Engineering\nExpected Graduation: May 2026'
        res = extract.extract_education_tenure(cv_text)
        self.assertEqual(res['grad_year'], 2026)
        self.assertEqual(res['start_year'], 2022)
        self.assertEqual(res['tenure_years'], 4)
        self.assertTrue(res['is_current_student'])

    def test_tenure_past_graduate(self):
        cv_text = 'Alex Wong\nEducation\nUniversity of California\nB.S. EECS\n2017 - 2021'
        res = extract.extract_education_tenure(cv_text)
        self.assertEqual(res['start_year'], 2017)
        self.assertEqual(res['grad_year'], 2021)
        self.assertEqual(res['tenure_years'], 4)
        self.assertFalse(res['is_current_student'])

    def test_tenure_precedence_over_high_school(self):
        cv_text = 'Student\nEducation\nGovernment College (Intermediate)\n2020 - 2022\nSuperior University\nBachelor of Science in Software Engineering\n2022 - 2026'
        res = extract.extract_education_tenure(cv_text)
        self.assertEqual(res['start_year'], 2022)
        self.assertEqual(res['grad_year'], 2026)
        self.assertEqual(res['degree_level'], 'bachelor')
        self.assertEqual(res['tenure_years'], 4)

    def test_project_estimation(self):
        cv_text = 'Projects\n1. AI Chatbot\nSome text\n2. E-Commerce Website\nSome text\n3. Real-time Dashboard\nData viz'
        count = extract.estimate_cv_project_count(cv_text)
        self.assertEqual(count, 3)

    def test_senior_sparse_projects_flagged(self):
        cv_info = {
            'text': 'Senior student sparse portfolio',
            'name': 'Sparse Candidate',
            'education_tenure': {'start_year': 2022, 'grad_year': 2026, 'tenure_years': 4, 'is_current_student': True},
            'skills': ['Python', 'Flask'],
            'projects': [{'title': 'P1'}, {'title': 'P2'}],
            'cv_repo_links': [],
        }
        res = analyzer.cross_check(cv_info, gh={'found': False, 'repos': []})
        self.assertTrue(res['anomalies']['senior_sparse_projects'])
        self.assertTrue(any('Senior Academic Discrepancy' in f for f in res['red_flags']))

    def test_senior_adequate_projects_not_flagged(self):
        cv_info = {
            'text': 'Senior student adequate portfolio',
            'name': 'Adequate Senior',
            'education_tenure': {'start_year': 2022, 'grad_year': 2026, 'tenure_years': 4, 'is_current_student': True},
            'skills': ['Python', 'Flask'],
            'projects': [{'title': 'P1'}, {'title': 'P2'}, {'title': 'P3'}, {'title': 'P4'}],
            'cv_repo_links': [],
        }
        res = analyzer.cross_check(cv_info, gh={'found': False, 'repos': []})
        self.assertFalse(res['anomalies']['senior_sparse_projects'])

    def test_unbacked_ai_claims_flagged(self):
        cv_info = {
            'text': 'Candidate claiming machine learning without projects',
            'name': 'AI Claimer',
            'skills': ['Machine Learning', 'Deep Learning'],
            'projects': [{'title': 'Todo List'}],
            'cv_repo_links': [],
        }
        gh = {'found': True, 'metrics': {'languages': ['HTML']}, 'repos': [{'name': 'site', 'description': '','readme_excerpt': '', 'topics': []}]}
        res = analyzer.cross_check(cv_info, gh=gh, username='aiclaimer')
        self.assertTrue(res['anomalies']['claims_ai'])
        self.assertTrue(res['anomalies']['unbacked_ai_claims'])
        self.assertTrue(any('Unbacked AI Skill Claim' in f for f in res['red_flags']))

    def test_backed_ai_claims_not_flagged(self):
        cv_info = {
            'text': 'Candidate with real AI projects',
            'name': 'AI Dev',
            'skills': ['Deep Learning', 'PyTorch'],
            'projects': [{'title': 'Vision Transformer for image classification', 'description': 'Computer vision model'}],
            'cv_repo_links': [],
        }
        gh = {
            'found': True,
            'metrics': {'languages': ['Python']},
            'repos': [{'name': 'diffusion-models', 'description': 'PyTorch generative AI machine learning', 'readme_excerpt': '', 'topics': ['deep-learning']}],
        }
        res = analyzer.cross_check(cv_info, gh=gh, username='aidev')
        self.assertTrue(res['anomalies']['claims_ai'])
        self.assertFalse(res['anomalies']['unbacked_ai_claims'])

if __name__ == '__main__':
    unittest.main()
