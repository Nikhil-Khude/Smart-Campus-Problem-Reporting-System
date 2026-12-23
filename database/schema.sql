CREATE DATABASE IF NOT EXISTS smart_campus
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;
USE smart_campus;

CREATE TABLE IF NOT EXISTS `USER` (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    institutional_email VARCHAR(150) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('STUDENT', 'ADMIN', 'WORKER') NOT NULL DEFAULT 'STUDENT',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS WORKER_REGISTRATION (
    registration_id INT AUTO_INCREMENT PRIMARY KEY,
    institutional_email VARCHAR(150) NOT NULL UNIQUE,
    added_by INT NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_worker_registration_admin FOREIGN KEY (added_by) REFERENCES `USER` (user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS WORKER_SERVICE_SKILL (
    worker_id INT NOT NULL,
    service_skill VARCHAR(100) NOT NULL,
    PRIMARY KEY (worker_id, service_skill),
    CONSTRAINT fk_worker_service_skill_worker
        FOREIGN KEY (worker_id) REFERENCES `USER` (user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS WORKER_REGISTRATION_SERVICE_SKILL (
    registration_id INT NOT NULL,
    service_skill VARCHAR(100) NOT NULL,
    PRIMARY KEY (registration_id, service_skill),
    CONSTRAINT fk_worker_registration_skill_registration
        FOREIGN KEY (registration_id) REFERENCES WORKER_REGISTRATION (registration_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS CATEGORY (
    category_id INT AUTO_INCREMENT PRIMARY KEY,
    category_name VARCHAR(100) NOT NULL UNIQUE,
    description VARCHAR(500)
);

CREATE TABLE IF NOT EXISTS PROBLEM_REPORT (
    report_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    category_id INT NOT NULL,
    title VARCHAR(150) NOT NULL,
    description TEXT NOT NULL,
    severity ENUM('LOW', 'MEDIUM', 'HIGH', 'CRITICAL') NOT NULL DEFAULT 'MEDIUM',
    status ENUM('SUBMITTED', 'UNDER_REVIEW', 'ASSIGNED', 'IN_PROGRESS', 'RESOLVED', 'REJECTED') NOT NULL DEFAULT 'SUBMITTED',
    location VARCHAR(200),
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_report_user FOREIGN KEY (user_id) REFERENCES `USER` (user_id),
    CONSTRAINT fk_report_category FOREIGN KEY (category_id) REFERENCES CATEGORY (category_id)
);

CREATE TABLE IF NOT EXISTS REPORT_IMAGE (
    image_id INT AUTO_INCREMENT PRIMARY KEY,
    report_id INT NOT NULL,
    image_path VARCHAR(500) NOT NULL,
    uploaded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_image_report FOREIGN KEY (report_id) REFERENCES PROBLEM_REPORT (report_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS WORKER_ASSIGNMENT (
    assignment_id INT AUTO_INCREMENT PRIMARY KEY,
    report_id INT NOT NULL,
    worker_id INT NOT NULL,
    assigned_by INT NOT NULL,
    assigned_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    due_at DATETIME NULL,
    assignment_status ENUM('ASSIGNED', 'IN_PROGRESS', 'COMPLETED') NOT NULL DEFAULT 'ASSIGNED',
    completion_image_path VARCHAR(500) NULL,
    CONSTRAINT fk_assignment_report FOREIGN KEY (report_id) REFERENCES PROBLEM_REPORT (report_id),
    CONSTRAINT fk_assignment_worker FOREIGN KEY (worker_id) REFERENCES `USER` (user_id),
    CONSTRAINT fk_assignment_admin FOREIGN KEY (assigned_by) REFERENCES `USER` (user_id)
);

CREATE TABLE IF NOT EXISTS ESCALATION_RECORD (
    escalation_id INT AUTO_INCREMENT PRIMARY KEY,
    report_id INT NOT NULL,
    escalated_by INT NOT NULL,
    reason TEXT NOT NULL,
    escalated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status VARCHAR(30) NOT NULL DEFAULT 'OPEN',
    CONSTRAINT fk_escalation_report FOREIGN KEY (report_id) REFERENCES PROBLEM_REPORT (report_id),
    CONSTRAINT fk_escalation_user FOREIGN KEY (escalated_by) REFERENCES `USER` (user_id)
);

CREATE TABLE IF NOT EXISTS EMAIL_NOTIFICATION (
    notification_id INT AUTO_INCREMENT PRIMARY KEY,
    report_id INT NOT NULL,
    user_id INT NOT NULL,
    sent_at DATETIME NULL,
    CONSTRAINT fk_notification_report FOREIGN KEY (report_id) REFERENCES PROBLEM_REPORT (report_id),
    CONSTRAINT fk_notification_user FOREIGN KEY (user_id) REFERENCES `USER` (user_id)
);

CREATE TABLE IF NOT EXISTS REPORT_STATUS_HISTORY (
    history_id INT AUTO_INCREMENT PRIMARY KEY,
    report_id INT NOT NULL,
    changed_by INT NULL,
    old_status ENUM('SUBMITTED', 'UNDER_REVIEW', 'ASSIGNED', 'IN_PROGRESS', 'RESOLVED', 'REJECTED') NULL,
    new_status ENUM('SUBMITTED', 'UNDER_REVIEW', 'ASSIGNED', 'IN_PROGRESS', 'RESOLVED', 'REJECTED') NOT NULL,
    note VARCHAR(255),
    changed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_history_report FOREIGN KEY (report_id) REFERENCES PROBLEM_REPORT (report_id) ON DELETE CASCADE,
    CONSTRAINT fk_history_user FOREIGN KEY (changed_by) REFERENCES `USER` (user_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS AUTH_LOGIN_ATTEMPT (
    identifier CHAR(64) PRIMARY KEY,
    failed_attempts INT NOT NULL DEFAULT 0,
    first_attempt_at DATETIME NOT NULL,
    locked_until DATETIME NULL
);

CREATE TABLE IF NOT EXISTS PASSWORD_RESET_TOKEN (
    reset_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    token_hash CHAR(64) NOT NULL UNIQUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at DATETIME NOT NULL,
    used_at DATETIME NULL,
    CONSTRAINT fk_password_reset_user FOREIGN KEY (user_id) REFERENCES `USER` (user_id) ON DELETE CASCADE,
    INDEX idx_password_reset_user_created (user_id, created_at),
    INDEX idx_password_reset_expires (expires_at)
);

INSERT IGNORE INTO CATEGORY (category_name, description) VALUES
    ('Accessibility', 'Access barriers, ramps and mobility support'),
    ('Cleaning', 'Waste, spills and sanitation'),
    ('Electrical', 'Lighting, outlets and electrical faults'),
    ('Grounds', 'Outdoor spaces, paths and landscaping'),
    ('IT & equipment', 'Campus technology and shared equipment'),
    ('Plumbing', 'Water supply, leaks and washrooms'),
    ('Safety', 'Campus safety concerns and hazards'),
    ('Infrastructure', 'Building, furniture and fixtures'),
    ('Other', 'Other campus problems');

CREATE TABLE IF NOT EXISTS NOTIFICATION_READ_STATE (
    user_id INT PRIMARY KEY,
    last_history_id INT NOT NULL DEFAULT 0,
    last_assignment_id INT NOT NULL DEFAULT 0,
    CONSTRAINT fk_notification_read_user
        FOREIGN KEY (user_id) REFERENCES `USER` (user_id) ON DELETE CASCADE
);
