import sys
sys.path.extend([".", ".."])
from CONSTANTS import *
from tree_sitter import Language, Parser, Node, Query
import tree_sitter_c  # 这个导入会自动注册 C 语言
from process.BasicDataLoader import BasicDataLoader

def find_function_declarator(node):
    if node.type == 'function_declarator':
        return node
    for child in node.children:
        result = find_function_declarator(child)
        if result:
            return result
    return None

def find_type_for_a_param(param_node):
    if param_node.type == 'primitive_type':
        return param_node.text.decode('utf-8')
    if param_node.type == 'struct_specifier':
        return "struct"

    for child in param_node.children:
        result = find_type_for_a_param(child)
        if result:
            return result
    return None


class CExtractor:
    def __init__(self):
        # 初始化 Tree-sitter 解析器
        self.language = Language(tree_sitter_c.language())
        self.parser = Parser(self.language)
    
    def parse_file(self, file_path: Path):
        """解析单个C文件"""
        if not file_path.is_file() or not file_path.suffix in {'.c', '.h'}:
            return "", []

        try:
            with open(file_path, 'rb') as f:
                source_code = f.read()
        except Exception as e:
            print(f"读取文件失败 {file_path}: {e}")
            return "", []

        # 解析生成AST
        tree = self.parser.parse(source_code)
        root_node = tree.root_node
        return source_code, root_node
    
    
   
    
    def extract_all_methods(self, root_node: Node):
        """提取文件中的所有方法"""
        methods = {}

        def find_function_declarator(node):
            if node.type == 'function_declarator':
                return node
            for child in node.children:
                result = find_function_declarator(child)
                if result:
                    return result
            return None

        def process_function_definition(node):
            declarator = node.child_by_field_name('declarator')
            if declarator.grammar_name == "pointer_declarator":
                item_type = "struct"
            else:
                item_type = "method"
            start_line = node.start_point[0] + 1
            end_line = node.end_point[0] + 1
            function_declarator = find_function_declarator(declarator)
            if function_declarator:
                name = None
                para_type = []
                for child in function_declarator.children:
                    if child.type == 'identifier':
                        name = child.text.decode('utf-8')
                        # print(name)
                    if child.type == "parameter_list":
                        for param_declaration in child.named_children:
                            s = find_type_for_a_param(param_declaration)
                            para_type.append(s)
                        # print(para_type)
                    if name and para_type:
                        methods[name] = [start_line, end_line, item_type, para_type]
                        # print(methods)
                        break

        def traverse_ast_iterative(root):
            visited = set()
            stack = [root]

            while stack:
                node = stack.pop()

                key = (node.start_byte, node.end_byte, node.type)
                if key in visited:
                    continue
                visited.add(key)

                if node.type == "function_definition":
                    # print(node.text.decode("utf-8"))
                    process_function_definition(node)

                # 反向压栈，保持原始遍历顺序
                for child in reversed(node.children):
                    stack.append(child)
        
        traverse_ast_iterative(root_node)
        # print("Done")
        return methods
                



def extract_single_file(item):
    extractor = CExtractor()
    source_code, root_node = extractor.parse_file(item)
    # source_code_lines = source_code.splitlines()
    # 提取所有方法
    methods = extractor.extract_all_methods(root_node)
    # for method in methods:
    #     print(method)
    #     print(methods[method][-1])
    #     for line in source_code_lines[methods[method][0] - 1:methods[method][1]]:
    #         print(line.decode('utf-8'))
    #     print("=" * 50)
    return methods


def extract_methods_in_whole_kernel(bug_id):
    data_loader = BasicDataLoader()
    save_to_file = data_loader.get_all_methods_file(bug_id)
    if save_to_file.exists():
        return
    kernel_dir = data_loader.get_kernel_dir_with_commit_id(bug_id)
    exclude_dir = kernel_dir / "tools"

    all_methods = {}
    for item in kernel_dir.rglob("*"):
        if item.is_file() and item.suffix in {'.c', '.h'} and exclude_dir not in item.parents and item.stat().st_size > 0:
            relative_path = item.relative_to(kernel_dir)
            methods = extract_single_file(item)
            if methods:
                # print(f"Processing {relative_path}")
                all_methods[str(relative_path)] = methods
    
    data_loader.save_all_methods(bug_id, all_methods)


if __name__ == "__main__":

    # use tree-sitter
    
    for bug_id in tqdm(bug_id_range, desc="Processing bugs", unit="bug"):
        extract_methods_in_whole_kernel(bug_id)
    