-- ==================================================
-- SMART CAMPUS PROBLEM REPORTING SYSTEM
-- TEAM TECH TITANS - GROUP 61
-- FINAL DATABASE SCHEMA
-- ==================================================

CREATE DATABASE IF NOT EXISTS smart_campus_db;

USE smart_campus_db;


-- ==================================================
-- TABLE 1: USER
-- ==================================================

CREATE TABLE `USER` (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    Institutional_Email VARCHAR(150) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NULL,
    role ENUM('Student', 'Administrator', 'Worker') NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;


-- ==================================================
-- TABLE 2: CATEGORY
-- ==================================================

CREATE TABLE CATEGORY (
    category_id INT AUTO_INCREMENT PRIMARY KEY,
    category_name VARCHAR(100) UNIQUE NOT NULL,
    Subcatagory_Name VARCHAR(255) NULL,
    Resolution_SLA_Hours INT NOT NULL
) ENGINE=InnoDB;


-- ==================================================
-- TABLE 3: PROBLEM_REPORT
-- ==================================================

CREATE TABLE PROBLEM_REPORT (
    Report_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    category_id INT NOT NULL,
    title VARCHAR(150) NOT NULL,
    description TEXT NOT NULL,

    current_status ENUM(
        'Pending',
        'Assigned',
        'In Progress',
        'Completed',
        'Resolved'
    ) NOT NULL,

    severity ENUM(
        'Low',
        'Medium',
        'High',
        'Critical'
    ) NOT NULL,

    resolution_deadline DATETIME NULL,
    submitted_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    resolved_at DATETIME NULL,

    CONSTRAINT fk_report_user
        FOREIGN KEY (user_id)
        REFERENCES `USER`(user_id),

    CONSTRAINT fk_report_category
        FOREIGN KEY (category_id)
        REFERENCES CATEGORY(category_id)
) ENGINE=InnoDB;


-- ==================================================
-- TABLE 4: REPORT_IMAGE
-- ==================================================

CREATE TABLE REPORT_IMAGE (
    image_id INT AUTO_INCREMENT PRIMARY KEY,
    report_id INT NOT NULL,
    image_path VARCHAR(500) NOT NULL,
    uploaded_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_image_report
        FOREIGN KEY (report_id)
        REFERENCES PROBLEM_REPORT(Report_id)
) ENGINE=InnoDB;


-- ==================================================
-- TABLE 5: WORKER_ASSIGNMENT
-- ==================================================

CREATE TABLE WORKER_ASSIGNMENT (
    assignment_id INT AUTO_INCREMENT PRIMARY KEY,
    report_id INT NOT NULL,
    worker_id INT NOT NULL,
    admin_id INT NOT NULL,
    assigned_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    progress_status VARCHAR(30) NOT NULL,
    completed_at DATETIME NULL,

    CONSTRAINT fk_assignment_report
        FOREIGN KEY (report_id)
        REFERENCES PROBLEM_REPORT(Report_id),

    CONSTRAINT fk_assignment_worker
        FOREIGN KEY (worker_id)
        REFERENCES `USER`(user_id),

    CONSTRAINT fk_assignment_admin
        FOREIGN KEY (admin_id)
        REFERENCES `USER`(user_id)
) ENGINE=InnoDB;


-- ==================================================
-- TABLE 6: EMAIL_NOTIFICATION
-- ==================================================

CREATE TABLE EMAIL_NOTIFICATION (
    notification_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    report_id INT NOT NULL,
    sent_at DATETIME NULL,
    updated_status VARCHAR(30) NOT NULL,

    CONSTRAINT fk_notification_user
        FOREIGN KEY (user_id)
        REFERENCES `USER`(user_id),

    CONSTRAINT fk_notification_report
        FOREIGN KEY (report_id)
        REFERENCES PROBLEM_REPORT(Report_id)
) ENGINE=InnoDB;


-- ==================================================
-- TABLE 7: ESCALATION_RECORD
-- ==================================================

CREATE TABLE ESCALATION_RECORD (
    escalation_id INT AUTO_INCREMENT PRIMARY KEY,
    report_id INT NOT NULL,
    initiated_by INT NOT NULL,
    reviewed_by INT NULL,
    escalation_reason TEXT NOT NULL,
    escalation_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    escalation_status ENUM(
        'Pending Review',
        'Reviewed',
        'Confirmed'
    ) NOT NULL,

    reviewed_at DATETIME NULL,

    CONSTRAINT fk_escalation_report
        FOREIGN KEY (report_id)
        REFERENCES PROBLEM_REPORT(Report_id),

    CONSTRAINT fk_escalation_initiator
        FOREIGN KEY (initiated_by)
        REFERENCES `USER`(user_id),

    CONSTRAINT fk_escalation_reviewer
        FOREIGN KEY (reviewed_by)
        REFERENCES `USER`(user_id)
) ENGINE=InnoDB;


-- ==================================================
-- TABLE 8: STATUS_HISTORY
-- ==================================================

CREATE TABLE STATUS_HISTORY (
    history_id INT AUTO_INCREMENT PRIMARY KEY,
    problem_id INT NOT NULL,
    changed_by INT NOT NULL,
    old_status VARCHAR(30) NULL,
    new_status VARCHAR(30) NOT NULL,
    change_note TEXT NULL,
    changed_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_history_report
        FOREIGN KEY (problem_id)
        REFERENCES PROBLEM_REPORT(Report_id),

    CONSTRAINT fk_history_user
        FOREIGN KEY (changed_by)
        REFERENCES `USER`(user_id)
) ENGINE=InnoDB;


-- ==================================================
-- VERIFY DATABASE
-- ==================================================

SHOW TABLES;

DESCRIBE USER;
DESCRIBE CATEGORY;
DESCRIBE PROBLEM_REPORT;
DESCRIBE REPORT_IMAGE;
DESCRIBE STATUS_HISTORY;
DESCRIBE WORKER_ASSIGNMENT;
DESCRIBE ESCALATION_RECORD;
DESCRIBE EMAIL_NOTIFICATION;