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
    


if __name__ == "__main__":

    # 测试数据
    test_data = {
        
    "virt/lib/irqbypass.c": {
        "__connect": [30,55
        ],
        "__disconnect": [58,75
        ],
        "irq_bypass_register_producer": [84,125
        ],
        "irq_bypass_unregister_producer": [135,169
        ],
        "irq_bypass_register_consumer": [179,221
        ],
        "irq_bypass_unregister_consumer": [231,265
        ]
    },
    "virt/kvm/vfio.c": {
        "kvm_vfio_file_set_kvm": [35,46
        ],
        "kvm_vfio_file_enforced_coherent": [48,62
        ],
        "kvm_vfio_update_coherency": [100,125
        ],
        "kvm_vfio_group_add": [127,175
        ],
        "kvm_vfio_group_del": [177,215
        ],
        "kvm_vfio_set_group": [262,286
        ],
        "kvm_vfio_set_attr": [288,298
        ],
        "kvm_vfio_has_attr": [300,318
        ],
        "kvm_vfio_destroy": [320,340
        ],
        "kvm_vfio_create": [352,372
        ],
        "kvm_vfio_ops_init": [374,377
        ],
        "kvm_vfio_ops_exit": [379,382
        ]
    },
    }

    # 测试 CompactJSONEncoder
    encoder = CompactJSONEncoder()
    json_str = encoder.encode(test_data)
    print(json_str)
    with open("test.json", "w") as f:
        f.write(json_str)
