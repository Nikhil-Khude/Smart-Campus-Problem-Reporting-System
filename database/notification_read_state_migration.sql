USE smart_campus;

CREATE TABLE IF NOT EXISTS NOTIFICATION_READ_STATE (
    user_id INT PRIMARY KEY,
    last_history_id INT NOT NULL DEFAULT 0,
    last_assignment_id INT NOT NULL DEFAULT 0,
    CONSTRAINT fk_notification_read_user
        FOREIGN KEY (user_id) REFERENCES `USER` (user_id) ON DELETE CASCADE
);
