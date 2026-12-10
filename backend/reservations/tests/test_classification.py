from datetime import timedelta

from config.test_utils import MONDAY, PortalTestCase, at, frozen_time
from notifications.models import Notification
from users.models import User
from users.student_info import PROGRAMS


class ClassifiedReservationsTests(PortalTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.student.program = PROGRAMS['BSIT']
        cls.student.save(update_fields=['program'])
        cls.other_student.program = PROGRAMS['BSIT']
        cls.other_student.classification = User.Classification.ALUMNI
        cls.other_student.save(update_fields=['program', 'classification'])
        cls.irregular_student = User.objects.create_user(
            email='irregular@test.edu', first_name='Ira', last_name='Student',
            classification=User.Classification.IRREGULAR, student_id='023A-00101',
            program=PROGRAMS['BSIT'],
        )
        cls.visitor = User.objects.create_user(
            email='visitor@test.edu', first_name='Ari', last_name='Visitor',
            classification=User.Classification.VISITOR,
        )

    def setUp(self):
        super().setUp()
        self.enterContext(frozen_time(at(hour=8)))
        self.regular = self.request_seats([self.seat])
        self.irregular = self.request_seats([self.computer], student=self.irregular_student)
        self.alumni = self.request_seats([self.seat2], student=self.other_student)
        self.guest = self.request_seats([self.table[0]], student=self.visitor)
        self.later = self.book_seat(seat=self.seat, day=MONDAY + timedelta(days=1))

    def list_reservations(self, **filters):
        response = self.client.get('/api/reservations/', filters)
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def test_combined_staff_filters_preserve_search_date_order_and_pagination(self):
        for staff in (self.admin, self.librarian, self.assistant):
            with self.subTest(role=staff.role):
                self.login_as(staff)
                result = self.list_reservations(
                    program=PROGRAMS['BSIT'], classification='regular', status='pending',
                    date=MONDAY.isoformat(), search=self.student.last_name,
                )
                self.assertEqual([r['id'] for r in result['results']], [self.regular.id])
                self.assertEqual(result['results'][0]['student']['classification_label'], 'Regular Student')

        page = self.list_reservations(program='BSIT', page_size=1, ordering='-start_at')
        self.assertEqual(page['count'], 4)
        self.assertEqual(page['results'][0]['id'], self.later.id)
        self.assertIsNotNone(page['next'])
        self.assertEqual(self.list_reservations(program='BSIT', page_size=1, page=2)['count'], 4)

    def test_irregular_filter_combines_with_program_and_shows_classification(self):
        self.login_as(self.librarian)
        results = self.list_reservations(program='BSIT', classification='irregular')['results']
        self.assertEqual([r['id'] for r in results], [self.irregular.id])
        self.assertEqual(results[0]['student']['program_code'], 'BSIT')
        self.assertEqual(results[0]['student']['classification_label'], 'Irregular Student')
        self.assertEqual(self.list_reservations(program='BSA', classification='irregular')['count'], 0)

    def test_faculty_can_approve_and_check_in_an_irregular_student(self):
        self.login_as(self.librarian)
        url = f'/api/reservations/{self.irregular.id}/'
        response = self.client.post(f'{url}approve/')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['status'], 'confirmed')
        self.assertEqual(response.data['student']['classification_label'], 'Irregular Student')

        with frozen_time(at(hour=11)):
            lookup = self.client.get('/api/reservations/lookup/', {'code': self.irregular.code})
            self.assertEqual(lookup.status_code, 200)
            self.assertEqual(lookup.data['id'], self.irregular.id)
            checked_in = self.client.post(f'{url}check-in/')
        self.assertEqual(checked_in.status_code, 200, checked_in.data)
        self.assertEqual(checked_in.data['status'], 'checked_in')

    def test_visitors_bypass_program_filter_and_alumni_serialize_with_program(self):
        self.login_as(self.librarian)
        alumni = self.list_reservations(program='BSIT', classification='alumni')['results']
        self.assertEqual([r['id'] for r in alumni], [self.alumni.id])
        self.assertEqual(alumni[0]['student']['program_code'], 'BSIT')
        self.assertEqual(alumni[0]['student']['classification_label'], 'Alumni Student')
        visitors = self.list_reservations(program='BSA', classification='visitor')['results']
        self.assertEqual([r['id'] for r in visitors], [self.guest.id])
        self.assertEqual(visitors[0]['student']['classification_label'], 'Visitor')
        self.assertIsNone(visitors[0]['student']['program_code'])

    def test_invalid_filters_and_student_scope(self):
        self.login_as(self.librarian)
        for filters in ({'classification': 'alumni,visitor'}, {'program': 'unlisted'}):
            response = self.client.get('/api/reservations/', filters)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(set(response.data['error']['fields']), set(filters))
        self.login_as(self.student)
        result = self.list_reservations(classification='visitor')
        self.assertEqual({r['id'] for r in result['results']}, {self.regular.id, self.later.id})

    def test_request_notices_include_classification_and_keep_unread_links(self):
        self.login_as(self.librarian)
        notices = Notification.objects.filter(user=self.librarian, title='New reservation request')
        for reservation, details in (
            (self.regular, 'BSIT · Regular Student'),
            (self.irregular, 'BSIT · Irregular Student'),
            (self.alumni, 'BSIT · Alumni Student'),
            (self.guest, 'Visitor'),
        ):
            notice = notices.get(link=f'/reservations/{reservation.id}')
            self.assertIn(f'{reservation.student.full_name} ({details}) requested', notice.message)
            self.assertIn('from 11:00 AM to 12:00 PM.', notice.message)
            self.assertFalse(notice.is_read)

        initial = self.client.get('/api/notifications/unread-count/').data['unread']
        notice = notices.get(link=f'/reservations/{self.irregular.id}')
        self.assertEqual(self.client.post(f'/api/notifications/{notice.id}/read/').status_code, 200)
        self.assertEqual(self.client.get(notice.link.replace('/reservations/', '/api/reservations/') + '/').status_code, 200)
        self.assertEqual(self.client.get('/api/notifications/unread-count/').data['unread'], initial - 1)
