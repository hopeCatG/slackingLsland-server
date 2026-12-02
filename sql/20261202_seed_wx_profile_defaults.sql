-- 先部署个人中心与站内消息建表 SQL，再执行本文件。重复执行保留已有运营配置。
SET NAMES utf8mb4;

INSERT INTO `system_config` (`config_key`, `config_value`, `remark`, `is_enabled`)
VALUES
  ('WX_CHECKIN_REWARD', '{"coins":5,"xp":20}', '每日签到划水币和成长值奖励', 1),
  ('WX_LEVEL_RULES', '[{"level":1,"name":"青铜划水员","minXp":0},{"level":2,"name":"白银划水员","minXp":100},{"level":3,"name":"黄金划水员","minXp":500},{"level":4,"name":"铂金划水员","minXp":3000}]', '等级称号与累计 XP 门槛，按等级升序', 1),
  ('WX_HELP_FAQ', '[{"question":"划水币怎么获得？","answer":"每天签到可以获得划水币，完成任务后也可以在任务中心领取。"},{"question":"在哪里查看人格测试历史？","answer":"打开「我的 → 我的创作」，即可查看已生成的人格报告。"},{"question":"签到按什么时间计算？","answer":"按北京时间每天计算一次，断签后连续天数从 1 天重新累计。"}]', '帮助与反馈页面常见问题', 1)
ON DUPLICATE KEY UPDATE `config_key` = VALUES(`config_key`);

INSERT INTO `wx_task_definition` (`task_key`, `title`, `description`, `event_type`, `target_count`, `cycle_type`, `reward_coins`, `reward_xp`, `is_enabled`)
VALUES
  ('first_personality', '首次完成人格测试', '完成一次打工人格测试并生成报告', 'personality_completed', 1, 1, 20, 100, 1),
  ('first_favorite', '首次收藏工具', '在首页收藏一个常用工具', 'tool_favorited', 1, 1, 5, 20, 1)
ON DUPLICATE KEY UPDATE `task_key` = VALUES(`task_key`);

-- 运营发布全员公告时使用 wx_inbox_message。以下是模板，填写真实内容和北京时间后单独执行。
-- INSERT INTO `wx_inbox_message` (`category`, `audience_type`, `title`, `summary`, `content`, `status`, `published_at`, `expires_at`)
-- VALUES ('system', 1, '公告标题', '列表摘要', '公告正文', 1, 'YYYY-MM-DD HH:MM:SS', NULL);
