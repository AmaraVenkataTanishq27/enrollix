-- Enrollix Course Registration Seed Data
-- Fictional 20-student dataset, 10 elective courses, prerequisites, schedules, and demo runs.

INSERT INTO students (student_id, student_name, fee_status) VALUES
    ('S101', 'Aarav Sharma', 'Paid'),
    ('S102', 'Ananya Rao', 'Unpaid'),
    ('S103', 'Rahul Kumar', 'Paid'),
    ('S104', 'Meera Nair', 'Paid'),
    ('S105', 'Karan Singh', 'Paid'),
    ('S106', 'Diya Patel', 'Paid'),
    ('S107', 'Vikram Joshi', 'Unpaid'),
    ('S108', 'Neha Gupta', 'Paid'),
    ('S109', 'Rohan Verma', 'Paid'),
    ('S110', 'Priya Menon', 'Paid'),
    ('S111', 'Aditya Kulkarni', 'Unpaid'),
    ('S112', 'Sneha Iyer', 'Paid'),
    ('S113', 'Ishaan Malhotra', 'Paid'),
    ('S114', 'Kavya Reddy', 'Paid'),
    ('S115', 'Arjun Deshmukh', 'Unpaid'),
    ('S116', 'Tanvi Chatterjee', 'Paid'),
    ('S117', 'Siddharth Joshi', 'Paid'),
    ('S118', 'Anjali Menon', 'Paid'),
    ('S119', 'Kabir Khanna', 'Unpaid'),
    ('S120', 'Riya Kapoor', 'Paid');

INSERT INTO courses (course_code, course_name, prerequisite, available_seats) VALUES
    ('CS301', 'Data Science', 'CS201', 10),
    ('CS302', 'Machine Learning', 'CS301', 5),
    ('CS303', 'Web Development', 'None', 8),
    ('CS304', 'Cloud Computing', 'CS202', 0),
    ('CS305', 'Cyber Security', 'CS201', 6),
    ('CS306', 'Quantum Computing', 'None', 1),
    ('CS307', 'Distributed Systems', 'CS202', 4),
    ('CS308', 'Natural Language Processing', 'CS302', 7),
    ('CS309', 'UI/UX Engineering', 'None', 12),
    ('CS310', 'Blockchain Systems', 'CS305', 3);

-- Completed prerequisite courses per student
INSERT INTO student_completed_courses (student_id, course_code) VALUES
    ('S101', 'CS201'),
    ('S101', 'CS202'),
    ('S102', 'CS201'),
    ('S102', 'CS202'),
    ('S103', 'CS202'),
    ('S104', 'CS201'),
    ('S104', 'CS202'),
    ('S105', 'CS201'),
    ('S105', 'CS202'),
    ('S105', 'CS301'),
    ('S106', 'CS201'),
    ('S106', 'CS202'),
    ('S106', 'CS301'),
    ('S107', 'CS201'),
    ('S109', 'CS201'),
    ('S109', 'CS202'),
    ('S109', 'CS301'),
    ('S110', 'CS201'),
    ('S110', 'CS202'),
    ('S110', 'CS301'),
    ('S110', 'CS305'),
    ('S111', 'CS201'),
    ('S111', 'CS202'),
    ('S111', 'CS301'),
    ('S112', 'CS201'),
    ('S112', 'CS202'),
    ('S112', 'CS301'),
    ('S113', 'CS201'),
    ('S113', 'CS202'),
    ('S113', 'CS301'),
    ('S113', 'CS302'),
    ('S114', 'CS201'),
    ('S114', 'CS202'),
    ('S115', 'CS201'),
    ('S115', 'CS202'),
    ('S115', 'CS301'),
    ('S116', 'CS201'),
    ('S116', 'CS202'),
    ('S116', 'CS301'),
    ('S116', 'CS305'),
    ('S117', 'CS202'),
    ('S118', 'CS201'),
    ('S118', 'CS202'),
    ('S118', 'CS301'),
    ('S120', 'CS201'),
    ('S120', 'CS202'),
    ('S120', 'CS301'),
    ('S120', 'CS302');

-- Course meeting schedules (24-hour HH:MM format)
INSERT INTO course_schedule (course_code, day_of_week, start_time, end_time) VALUES
    ('CS301', 'Monday', '09:00', '10:30'),
    ('CS301', 'Wednesday', '09:00', '10:30'),
    ('CS302', 'Tuesday', '10:00', '11:30'),
    ('CS302', 'Thursday', '10:00', '11:30'),
    ('CS303', 'Monday', '10:00', '11:30'),
    ('CS303', 'Wednesday', '10:00', '11:30'),
    ('CS304', 'Friday', '14:00', '15:30'),
    ('CS305', 'Tuesday', '10:30', '12:00'),
    ('CS305', 'Thursday', '10:30', '12:00'),
    ('CS306', 'Friday', '09:00', '10:30'),
    ('CS307', 'Tuesday', '14:00', '15:30'),
    ('CS307', 'Thursday', '14:00', '15:30'),
    ('CS308', 'Monday', '14:00', '15:30'),
    ('CS308', 'Wednesday', '14:00', '15:30'),
    ('CS309', 'Friday', '10:30', '12:00'),
    ('CS310', 'Wednesday', '15:30', '17:00');

-- Existing confirmed registrations (S105->CS301 supports TC-05 timetable conflict)
INSERT INTO course_registrations (registration_id, student_id, course_code, registered_at, registration_status) VALUES
    ('REG-SEED-001', 'S105', 'CS301', '2026-12-01T09:00:00+00:00', 'CONFIRMED'),
    ('REG-SEED-002', 'S109', 'CS302', '2026-12-02T10:15:00+00:00', 'CONFIRMED'),
    ('REG-SEED-003', 'S110', 'CS309', '2026-12-03T11:30:00+00:00', 'CONFIRMED'),
    ('REG-SEED-004', 'S113', 'CS308', '2026-12-04T10:00:00+00:00', 'CONFIRMED'),
    ('REG-SEED-005', 'S116', 'CS310', '2026-12-05T13:20:00+00:00', 'CONFIRMED');

-- Sample workflow runs across every status so Dashboard, Monitor, Approval, and History are populated
INSERT INTO registration_runs (run_id, student_id, course_code, current_step, run_status, pending_approval, updated_at) VALUES
    ('RUN-DEMO-001', 'S105', 'CS301', 'completed', 'COMPLETED', 0, '2026-12-01T09:00:00+00:00'),
    ('RUN-DEMO-002', 'S106', 'CS302', 'approval_pending', 'PENDING_APPROVAL', 1, '2026-12-09T14:20:00+00:00'),
    ('RUN-DEMO-003', 'S110', 'CS307', 'fee_verification', 'PAUSED', 0, '2026-12-09T16:05:00+00:00'),
    ('RUN-DEMO-004', 'S107', 'CS301', 'fee_verification', 'FAILED', 0, '2026-12-08T11:45:00+00:00'),
    ('RUN-DEMO-005', 'S112', 'CS309', 'rejected', 'REJECTED', 0, '2026-12-07T15:10:00+00:00'),
    ('RUN-DEMO-006', 'S113', 'CS308', 'completed', 'COMPLETED', 0, '2026-12-04T10:00:00+00:00'),
    ('RUN-DEMO-007', 'S116', 'CS310', 'completed', 'COMPLETED', 0, '2026-12-05T13:20:00+00:00');

INSERT INTO run_steps (run_id, step_name, step_status, result_message) VALUES
    -- RUN-DEMO-001 (COMPLETED)
    ('RUN-DEMO-001', 'student_verification', 'PASSED', 'Student verified: Karan Singh (S105).'),
    ('RUN-DEMO-001', 'prerequisite_verification', 'PASSED', 'Prerequisite ''CS201'' completed by student S105.'),
    ('RUN-DEMO-001', 'fee_verification', 'PASSED', 'Fee status verified as ''Paid'' for student S105.'),
    ('RUN-DEMO-001', 'seat_availability', 'PASSED', 'Seat check passed: 11 seat(s) available in CS301.'),
    ('RUN-DEMO-001', 'timetable_conflict', 'PASSED', 'No timetable conflicts found for S105 with CS301.'),

    -- RUN-DEMO-002 (PENDING_APPROVAL)
    ('RUN-DEMO-002', 'student_verification', 'PASSED', 'Student verified: Diya Patel (S106).'),
    ('RUN-DEMO-002', 'prerequisite_verification', 'PASSED', 'Prerequisite ''CS301'' completed by student S106.'),
    ('RUN-DEMO-002', 'fee_verification', 'PASSED', 'Fee status verified as ''Paid'' for student S106.'),
    ('RUN-DEMO-002', 'seat_availability', 'PASSED', 'Seat check passed: 5 seat(s) available in CS302.'),
    ('RUN-DEMO-002', 'timetable_conflict', 'PASSED', 'No timetable conflicts found for S106 with CS302.'),

    -- RUN-DEMO-003 (PAUSED after 2 steps)
    ('RUN-DEMO-003', 'student_verification', 'PASSED', 'Student verified: Priya Menon (S110).'),
    ('RUN-DEMO-003', 'prerequisite_verification', 'PASSED', 'Prerequisite ''CS202'' completed by student S110.'),

    -- RUN-DEMO-004 (FAILED at step 3)
    ('RUN-DEMO-004', 'student_verification', 'PASSED', 'Student verified: Vikram Joshi (S107).'),
    ('RUN-DEMO-004', 'prerequisite_verification', 'PASSED', 'Prerequisite ''CS201'' completed by student S107.'),
    ('RUN-DEMO-004', 'fee_verification', 'FAILED', 'Fee clearance failed for Vikram Joshi (S107): current fee_status is ''Unpaid''.'),

    -- RUN-DEMO-005 (REJECTED after passing all 5 checks)
    ('RUN-DEMO-005', 'student_verification', 'PASSED', 'Student verified: Sneha Iyer (S112).'),
    ('RUN-DEMO-005', 'prerequisite_verification', 'PASSED', 'No prerequisite required for CS309 (UI/UX Engineering).'),
    ('RUN-DEMO-005', 'fee_verification', 'PASSED', 'Fee status verified as ''Paid'' for student S112.'),
    ('RUN-DEMO-005', 'seat_availability', 'PASSED', 'Seat check passed: 12 seat(s) available in CS309.'),
    ('RUN-DEMO-005', 'timetable_conflict', 'PASSED', 'No timetable conflicts found for S112 with CS309.'),

    -- RUN-DEMO-006 (COMPLETED)
    ('RUN-DEMO-006', 'student_verification', 'PASSED', 'Student verified: Ishaan Malhotra (S113).'),
    ('RUN-DEMO-006', 'prerequisite_verification', 'PASSED', 'Prerequisite ''CS302'' completed by student S113.'),
    ('RUN-DEMO-006', 'fee_verification', 'PASSED', 'Fee status verified as ''Paid'' for student S113.'),
    ('RUN-DEMO-006', 'seat_availability', 'PASSED', 'Seat check passed: 8 seat(s) available in CS308.'),
    ('RUN-DEMO-006', 'timetable_conflict', 'PASSED', 'No timetable conflicts found for S113 with CS308.'),

    -- RUN-DEMO-007 (COMPLETED)
    ('RUN-DEMO-007', 'student_verification', 'PASSED', 'Student verified: Tanvi Chatterjee (S116).'),
    ('RUN-DEMO-007', 'prerequisite_verification', 'PASSED', 'Prerequisite ''CS305'' completed by student S116.'),
    ('RUN-DEMO-007', 'fee_verification', 'PASSED', 'Fee status verified as ''Paid'' for student S116.'),
    ('RUN-DEMO-007', 'seat_availability', 'PASSED', 'Seat check passed: 4 seat(s) available in CS310.'),
    ('RUN-DEMO-007', 'timetable_conflict', 'PASSED', 'No timetable conflicts found for S116 with CS310.');
