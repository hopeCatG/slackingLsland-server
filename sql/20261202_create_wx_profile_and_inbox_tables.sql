-- 小程序个人中心与站内消息，适用于 MySQL 5.7。
-- 在已有 wx_mini_user 表的数据库中执行。签到业务日期按北京时间计算。
-- 签到奖励和等级规则沿用 system_config，配置键为 WX_CHECKIN_REWARD、WX_LEVEL_RULES。

SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS `wx_user_asset` (
  `user_id` BIGINT UNSIGNED NOT NULL COMMENT 'wx_mini_user.id',
  `coin_balance` BIGINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '当前划水币余额',
  `total_xp` BIGINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '累计成长值',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`user_id`),
  CONSTRAINT `fk_wx_user_asset_user`
    FOREIGN KEY (`user_id`) REFERENCES `wx_mini_user` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='用户划水币与成长值账户';

CREATE TABLE IF NOT EXISTS `wx_user_asset_log` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL COMMENT 'wx_mini_user.id',
  `coin_delta` BIGINT NOT NULL DEFAULT 0 COMMENT '本次划水币变动量',
  `xp_delta` BIGINT NOT NULL DEFAULT 0 COMMENT '本次成长值变动量',
  `coin_balance_after` BIGINT UNSIGNED NOT NULL COMMENT '变动后划水币余额',
  `total_xp_after` BIGINT UNSIGNED NOT NULL COMMENT '变动后累计成长值',
  `source_type` VARCHAR(32) NOT NULL COMMENT '业务来源类型，如 checkin 或 task_claim',
  `source_id` BIGINT UNSIGNED NOT NULL COMMENT '对应的签到记录 ID 或用户任务 ID',
  `description` VARCHAR(255) NOT NULL COMMENT '流水页面展示的变动说明',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_wx_asset_log_source` (`user_id`, `source_type`, `source_id`),
  KEY `idx_wx_asset_log_user_time` (`user_id`, `created_at`, `id`),
  CONSTRAINT `fk_wx_asset_log_user`
    FOREIGN KEY (`user_id`) REFERENCES `wx_user_asset` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='用户划水币与成长值流水';

CREATE TABLE IF NOT EXISTS `wx_user_checkin` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL COMMENT 'wx_mini_user.id',
  `checkin_date` DATE NOT NULL COMMENT '按北京时间计算的签到日期',
  `streak_days` INT UNSIGNED NOT NULL COMMENT '本次签到完成后的连续天数',
  `checked_in_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '实际签到时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_wx_checkin_user_date` (`user_id`, `checkin_date`),
  CONSTRAINT `fk_wx_checkin_user`
    FOREIGN KEY (`user_id`) REFERENCES `wx_mini_user` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='用户每日签到记录';

CREATE TABLE IF NOT EXISTS `wx_task_definition` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `task_key` VARCHAR(48) NOT NULL COMMENT '稳定的任务编码',
  `title` VARCHAR(100) NOT NULL COMMENT '任务名称',
  `description` VARCHAR(255) NOT NULL COMMENT '完成条件说明',
  `event_type` VARCHAR(32) NOT NULL COMMENT '触发事件，如 personality_completed 或 tool_favorited',
  `target_count` INT UNSIGNED NOT NULL DEFAULT 1 COMMENT '达成任务需要的次数',
  `cycle_type` TINYINT UNSIGNED NOT NULL DEFAULT 1 COMMENT '1一次性 2每日 3每周',
  `reward_coins` INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '任务奖励划水币',
  `reward_xp` INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '任务奖励成长值',
  `is_enabled` TINYINT UNSIGNED NOT NULL DEFAULT 1 COMMENT '1启用 0停用',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_wx_task_definition_key` (`task_key`),
  KEY `idx_wx_task_definition_event` (`event_type`, `is_enabled`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='任务中心任务定义';

CREATE TABLE IF NOT EXISTS `wx_user_task` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL COMMENT 'wx_mini_user.id',
  `task_id` BIGINT UNSIGNED NOT NULL COMMENT 'wx_task_definition.id',
  `cycle_key` VARCHAR(16) NOT NULL COMMENT '一次性为 once，每日为 YYYY-MM-DD，每周为 ISO 周 YYYY-Www',
  `progress` INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '已完成次数',
  `reward_coins` INT UNSIGNED NULL COMMENT '任务达成时冻结的划水币奖励',
  `reward_xp` INT UNSIGNED NULL COMMENT '任务达成时冻结的成长值奖励',
  `completed_at` DATETIME NULL COMMENT '任务达成时间，空表示尚未达成',
  `claimed_at` DATETIME NULL COMMENT '奖励领取时间，空表示尚未领取',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_wx_user_task_cycle` (`user_id`, `task_id`, `cycle_key`),
  KEY `idx_wx_user_task_definition` (`task_id`),
  KEY `idx_wx_user_task_claimable` (`user_id`, `claimed_at`, `completed_at`),
  CONSTRAINT `fk_wx_user_task_user`
    FOREIGN KEY (`user_id`) REFERENCES `wx_mini_user` (`id`),
  CONSTRAINT `fk_wx_user_task_definition`
    FOREIGN KEY (`task_id`) REFERENCES `wx_task_definition` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='用户任务进度与领取记录';

CREATE TABLE IF NOT EXISTS `wx_user_favorite` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` BIGINT UNSIGNED NOT NULL COMMENT 'wx_mini_user.id',
  `tool_key` VARCHAR(48) NOT NULL COMMENT '被收藏的小程序工具编码',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '收藏时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_wx_user_favorite_tool` (`user_id`, `tool_key`),
  KEY `idx_wx_user_favorite_time` (`user_id`, `created_at`, `id`),
  CONSTRAINT `fk_wx_user_favorite_user`
    FOREIGN KEY (`user_id`) REFERENCES `wx_mini_user` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='用户收藏的工具';

CREATE TABLE IF NOT EXISTS `wx_user_feedback` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `feedback_no` CHAR(26) NOT NULL COMMENT '对外反馈编号',
  `user_id` BIGINT UNSIGNED NOT NULL COMMENT 'wx_mini_user.id',
  `category` VARCHAR(32) NOT NULL COMMENT '反馈分类编码',
  `content` TEXT NOT NULL COMMENT '反馈正文',
  `contact` VARCHAR(128) NULL COMMENT '用户选填的联系方式',
  `status` TINYINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '0待处理 1处理中 2已处理',
  `handled_at` DATETIME NULL COMMENT '处理完成时间',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '提交时间',
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_wx_feedback_no` (`feedback_no`),
  KEY `idx_wx_feedback_status_time` (`status`, `created_at`, `id`),
  KEY `idx_wx_feedback_user` (`user_id`),
  CONSTRAINT `fk_wx_feedback_user`
    FOREIGN KEY (`user_id`) REFERENCES `wx_mini_user` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='小程序用户反馈';

CREATE TABLE IF NOT EXISTS `wx_inbox_message` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `category` VARCHAR(32) NOT NULL COMMENT '消息类别，如 system、welcome、reward',
  `audience_type` TINYINT UNSIGNED NOT NULL COMMENT '1全员公告 2个人通知',
  `recipient_user_id` BIGINT UNSIGNED NULL COMMENT '个人通知的接收用户，全员公告为空',
  `dedup_key` VARCHAR(100) NULL COMMENT '业务消息去重键，运营手动发布可为空',
  `title` VARCHAR(120) NOT NULL COMMENT '消息标题',
  `summary` VARCHAR(255) NOT NULL COMMENT '列表摘要',
  `content` TEXT NOT NULL COMMENT '消息正文',
  `target_type` VARCHAR(32) NULL COMMENT '小程序内部跳转类型',
  `target_key` VARCHAR(64) NULL COMMENT '跳转目标关联编号',
  `status` TINYINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '0草稿 1已发布 2已下线',
  `published_at` DATETIME NULL COMMENT '消息开始可见时间',
  `expires_at` DATETIME NULL COMMENT '消息停止可见时间，空表示长期有效',
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_wx_inbox_message_dedup` (`dedup_key`),
  KEY `idx_wx_inbox_message_visible` (`audience_type`, `recipient_user_id`, `status`, `published_at`, `id`),
  KEY `idx_wx_inbox_message_recipient` (`recipient_user_id`),
  CONSTRAINT `fk_wx_inbox_message_recipient`
    FOREIGN KEY (`recipient_user_id`) REFERENCES `wx_mini_user` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='站内公告与个人通知';

CREATE TABLE IF NOT EXISTS `wx_inbox_message_read` (
  `user_id` BIGINT UNSIGNED NOT NULL COMMENT '已读的用户 ID',
  `message_id` BIGINT UNSIGNED NOT NULL COMMENT 'wx_inbox_message.id',
  `read_at` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) COMMENT '用户首次已读时间，重复阅读保留原值',
  PRIMARY KEY (`user_id`, `message_id`),
  KEY `idx_wx_inbox_read_message` (`message_id`),
  CONSTRAINT `fk_wx_inbox_read_user`
    FOREIGN KEY (`user_id`) REFERENCES `wx_mini_user` (`id`),
  CONSTRAINT `fk_wx_inbox_read_message`
    FOREIGN KEY (`message_id`) REFERENCES `wx_inbox_message` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='用户站内消息首次已读记录';
