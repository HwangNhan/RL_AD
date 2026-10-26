"""Reference shortest action-count search, respecting env.max_steps."""
from collections import deque


def check_reachability_bfs(env):
    initial = env.initial_state() if hasattr(env, 'initial_state') else frozenset({env.entry_node})
    queue = deque([(initial, [], 0)])
    visited = {initial}
    while queue:
        state, path, depth = queue.popleft()
        if env.is_goal(state):
            return True, path
        if depth >= env.max_steps:
            continue
        for action_id in env.get_available_actions(state):
            next_state, _, terminated, truncated, info = env.transition(state, action_id, depth)
            next_path = path + [action_id]
            if info['reached_target']:
                return True, next_path
            if not terminated and not truncated and next_state not in visited:
                visited.add(next_state)
                queue.append((next_state, next_path, depth + 1))
    return False, []
