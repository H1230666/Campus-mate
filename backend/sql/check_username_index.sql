-- MySQL 8：应用建表后执行。检查唯一索引及实际查询计划中的 key 列。
-- ORM 已声明 unique=True, index=True，避免在已有数据库上重复创建。
SHOW INDEX FROM `user` WHERE Column_name = 'username';
EXPLAIN SELECT id FROM `user` WHERE username = 'student01' LIMIT 1;
