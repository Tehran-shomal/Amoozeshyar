from django.test import SimpleTestCase

from apps.core.models import Constant, Student, StudentAcademicRules


class StudentAcademicRulesTests(SimpleTestCase):

    def make_student(self, level_code, completed_terms=0):
        level = Constant(
            category="educational_level",
            code=level_code,
            label=level_code,
        )

        return Student(
            educational_level=level,
            completed_terms=completed_terms,
        )

    def test_bachelor_non_continuous_has_four_maximum_terms(self):
        self.assertEqual(
            StudentAcademicRules.MAX_TERMS["bachelor_non_continuous"],
            4,
        )

    def test_new_student_has_four_remaining_terms(self):
        student = self.make_student("bachelor_non_continuous")

        self.assertEqual(student.remaining_terms, 4)

    def test_student_after_three_completed_terms_has_one_remaining(self):
        student = self.make_student(
            "bachelor_non_continuous",
            completed_terms=3,
        )

        self.assertEqual(student.remaining_terms, 1)

    def test_student_after_four_completed_terms_has_no_remaining_terms(self):
        student = self.make_student(
            "bachelor_non_continuous",
            completed_terms=4,
        )

        self.assertEqual(student.remaining_terms, 0)

    def test_existing_bachelor_still_has_eight_terms(self):
        student = self.make_student("bachelor")

        self.assertEqual(student.remaining_terms, 8)