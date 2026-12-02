-- 初始化 2048 与三套官方主题，适用于 MySQL 5.7.44。
-- 先建 game_ 表。重复执行保留已有目录、素材和主题配置。
SET NAMES utf8mb4;

START TRANSACTION;

INSERT INTO `game_catalog` (`code`, `name`, `sort`)
VALUES ('2048', '2048', 10)
ON DUPLICATE KEY UPDATE `code` = VALUES(`code`);

-- builtin/ 是 H5 静态素材标识。服务端将它转换为 ./game-assets/ 下的相对路径。
INSERT INTO `game_asset` (`owner_user_id`, `object_key`, `mime_type`, `byte_size`, `width`, `height`) VALUES
  (NULL, 'builtin/2048/cupcakes/2.jpg', 'image/jpeg', 7589, 192, 192),
  (NULL, 'builtin/2048/cupcakes/4.jpg', 'image/jpeg', 9361, 192, 192),
  (NULL, 'builtin/2048/cupcakes/8.jpg', 'image/jpeg', 8137, 192, 192),
  (NULL, 'builtin/2048/cupcakes/16.jpg', 'image/jpeg', 10127, 192, 192),
  (NULL, 'builtin/2048/cupcakes/32.jpg', 'image/jpeg', 9794, 192, 192),
  (NULL, 'builtin/2048/cupcakes/64.jpg', 'image/jpeg', 9608, 192, 192),
  (NULL, 'builtin/2048/cupcakes/128.jpg', 'image/jpeg', 10592, 192, 192),
  (NULL, 'builtin/2048/cupcakes/256.jpg', 'image/jpeg', 10879, 192, 192),
  (NULL, 'builtin/2048/cupcakes/512.jpg', 'image/jpeg', 10957, 192, 192),
  (NULL, 'builtin/2048/cupcakes/1024.jpg', 'image/jpeg', 10414, 192, 192),
  (NULL, 'builtin/2048/cupcakes/2048.jpg', 'image/jpeg', 9970, 192, 192),
  (NULL, 'builtin/2048/cupcakes/4096.jpg', 'image/jpeg', 10228, 192, 192),
  (NULL, 'builtin/2048/cupcakes/8192.jpg', 'image/jpeg', 9737, 192, 192),
  (NULL, 'builtin/2048/cats/2.jpg', 'image/jpeg', 9518, 192, 192),
  (NULL, 'builtin/2048/cats/4.jpg', 'image/jpeg', 9388, 192, 192),
  (NULL, 'builtin/2048/cats/8.jpg', 'image/jpeg', 9967, 192, 192),
  (NULL, 'builtin/2048/cats/16.jpg', 'image/jpeg', 7054, 192, 192),
  (NULL, 'builtin/2048/cats/32.jpg', 'image/jpeg', 9809, 192, 192),
  (NULL, 'builtin/2048/cats/64.jpg', 'image/jpeg', 7953, 192, 192),
  (NULL, 'builtin/2048/cats/128.jpg', 'image/jpeg', 10965, 192, 192),
  (NULL, 'builtin/2048/cats/256.jpg', 'image/jpeg', 10286, 192, 192),
  (NULL, 'builtin/2048/cats/512.jpg', 'image/jpeg', 8608, 192, 192),
  (NULL, 'builtin/2048/cats/1024.jpg', 'image/jpeg', 10034, 192, 192),
  (NULL, 'builtin/2048/cats/2048.jpg', 'image/jpeg', 11498, 192, 192),
  (NULL, 'builtin/2048/cats/4096.jpg', 'image/jpeg', 9121, 192, 192),
  (NULL, 'builtin/2048/cats/8192.jpg', 'image/jpeg', 9510, 192, 192)
ON DUPLICATE KEY UPDATE `object_key` = VALUES(`object_key`);

INSERT INTO `game_theme` (`game_id`, `owner_user_id`, `code`, `name`, `config_json`, `sort`)
SELECT catalog.id, NULL, 'classic', '经典数字', JSON_OBJECT('tiles', JSON_OBJECT()), 10
FROM `game_catalog` AS catalog
WHERE catalog.code = '2048'
ON DUPLICATE KEY UPDATE `code` = VALUES(`code`);

-- 以素材键查实际 ID，适用于每套环境不同的自增主键。
INSERT INTO `game_theme` (`game_id`, `owner_user_id`, `code`, `name`, `config_json`, `sort`)
SELECT catalog.id, NULL, templates.theme_code, templates.theme_name,
       JSON_OBJECT('tiles', JSON_OBJECTAGG(
         SUBSTRING_INDEX(SUBSTRING_INDEX(asset.object_key, '/', -1), '.', 1), asset.id
       )),
       templates.display_order
FROM `game_catalog` AS catalog
CROSS JOIN (
  SELECT 'cupcakes' AS theme_code, '纸杯蛋糕' AS theme_name, 20 AS display_order
  UNION ALL SELECT 'cats', '猫猫', 30
) AS templates
JOIN `game_asset` AS asset ON asset.owner_user_id IS NULL
  AND asset.object_key LIKE CONCAT('builtin/2048/', templates.theme_code, '/%.jpg')
WHERE catalog.code = '2048'
GROUP BY catalog.id, templates.theme_code, templates.theme_name, templates.display_order
HAVING COUNT(*) = 13
ON DUPLICATE KEY UPDATE `code` = VALUES(`code`);

COMMIT;
