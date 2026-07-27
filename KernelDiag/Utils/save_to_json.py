import json
from pathlib import Path
from json import JSONEncoder
import numpy as np

class CompactJSONEncoder(JSONEncoder):
    """自定义JSON编码器，只缩进前两级"""

    def default(self, obj):
        if isinstance(obj, (np.int64, np.int32)):
            return int(obj)  # 转换为 Python 原生的 int
        # elif isinstance(obj, (np.float64, np.float32)):
        #     return float(obj)  # 转换为 Python 原生的 float
        raise TypeError
    
    def encode(self, data, max_indent_level=2, indent_num=4):
        standard_json = json.dumps(data, indent=indent_num, default=self.default)
    
        lines = standard_json.split('\n')
        result_lines = []
        
        for line in lines:
            # 计算缩进级别
            indent_count = len(line) - len(line.lstrip(' '))
            level = indent_count // indent_num
            
            if level <= max_indent_level:
                # 前两级保持原样
                if level == max_indent_level and line.strip() and line.strip().rstrip(',').endswith(('}', ']')):
                    result_lines[-1] += line.strip()
                else:
                    result_lines.append(line)
            else:
                # 三级及以后，移除所有缩进
                result_lines[-1] += line.lstrip(' ')

        return '\n'.join(result_lines)
    
