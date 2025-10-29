#!/usr/bin/env -S pixi exec --spec python=3.12 --spec typer --spec magicgui --spec qtpy --spec pyside6 --spec ros-jazzy-ros-base -c conda-forge -c robostack-jazzy -- python
"""
Automatic GUI generator for ros2 command.
"""
import subprocess
import re
import sys
import json
import os
import shlex
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any
from magicgui import magicgui
from magicgui.widgets import Container, PushButton, ComboBox, TextEdit
from qtpy.QtWidgets import QApplication, QVBoxLayout, QWidget, QLabel, QScrollArea
from qtpy.QtCore import Qt
import typer


@dataclass
class CommandOption:
    """Represents a CLI option/flag"""
    names: List[str]  # e.g., ['-v', '--verbose']
    description: str
    arg_type: str = "flag"  # flag, string, int, path, choice
    choices: List[str] = field(default_factory=list)
    required: bool = False


@dataclass
class PositionalArgument:
    """Represents a positional CLI argument"""
    name: str
    description: str
    required: bool = True


@dataclass
class CommandSchema:
    """Represents a CLI command structure"""
    name: str
    description: str
    positional_args: List[PositionalArgument] = field(default_factory=list)
    options: List[CommandOption] = field(default_factory=list)
    subcommands: Dict[str, 'CommandSchema'] = field(default_factory=dict)  # Recursive structure


class HelpParser:
    """Parse CLI help text into structured format"""
    
    def parse_help(self, command: List[str], recursive: bool = False, max_depth: int = 3, current_depth: int = 0) -> Optional[CommandSchema]:
        """Execute command --help and parse output recursively"""
        try:
            result = subprocess.run(
                command + ['--help'],
                capture_output=True,
                text=True,
                timeout=5
            )
            schema = self._parse_help_text(result.stdout, command[-1])
            
            # Recursively parse subcommands if enabled and not too deep
            if recursive and schema and current_depth < max_depth:
                subcommand_names = list(schema.subcommands.keys())
                for subcmd_name in subcommand_names:
                    subcmd_schema = self.parse_help(
                        command + [subcmd_name], 
                        recursive=True, 
                        max_depth=max_depth,
                        current_depth=current_depth + 1
                    )
                    if subcmd_schema:
                        schema.subcommands[subcmd_name] = subcmd_schema
            
            return schema
        except Exception as e:
            print(f"Error parsing {' '.join(command)}: {e}")
            return None
    
    def _parse_help_text(self, text: str, cmd_name: str) -> CommandSchema:
        """Parse help text into CommandSchema"""
        lines = text.split('\n')
        schema = CommandSchema(name=cmd_name, description="")
        
        # Extract description (usually first non-empty line)
        for line in lines:
            if line.strip() and not line.startswith('usage:'):
                schema.description = line.strip()
                break
        
        # Find Commands/Subcommands/Positional/Options sections
        in_commands = False
        in_positional = False
        in_options = False
        
        for i, line in enumerate(lines):
            line_lower = line.lower()
            
            # Detect sections
            if 'commands:' in line_lower or 'subcommands:' in line_lower or line.strip() == 'Commands:':
                in_commands = True
                in_positional = False
                in_options = False
                continue
            elif 'positional arguments:' in line_lower:
                in_positional = True
                in_commands = False
                in_options = False
                continue
            elif 'options:' in line_lower or 'optional arguments:' in line_lower:
                in_options = True
                in_positional = False
                in_commands = False
                continue
            elif line and not line[0].isspace() and ':' in line:
                in_commands = False
                in_positional = False
                in_options = False
            
            # Parse subcommands
            if in_commands and line.strip():
                # Format: "  command    Description"
                match = re.match(r'\s+(\w+[\w-]*)\s+(.*)', line)
                if match:
                    subcmd_name = match.group(1)
                    subcmd_desc = match.group(2).strip()
                    # Store as placeholder schema (will be filled if recursive)
                    schema.subcommands[subcmd_name] = CommandSchema(
                        name=subcmd_name, 
                        description=subcmd_desc
                    )
            
            # Parse positional arguments
            if in_positional and line.strip():
                pos_arg = self._parse_positional_line(line)
                if pos_arg:
                    schema.positional_args.append(pos_arg)
            
            # Parse options
            if in_options and line.strip():
                option = self._parse_option_line(line)
                if option:
                    schema.options.append(option)
        
        return schema
    
    def _parse_positional_line(self, line: str) -> Optional[PositionalArgument]:
        """Parse a single positional argument line"""
        # Match patterns like:
        # node_name             Node name to request information
        # topic_name            Name of the ROS topic
        
        match = re.match(r'\s+([a-zA-Z_][\w-]*)\s+(.*)', line)
        if not match:
            return None
        
        arg_name = match.group(1)
        description = match.group(2).strip()
        
        # Positional args in help text are typically required
        # unless they're shown as [optional]
        required = not (line.startswith('  [') or '(optional)' in line.lower())
        
        return PositionalArgument(
            name=arg_name,
            description=description,
            required=required
        )
    
    def _parse_option_line(self, line: str) -> Optional[CommandOption]:
        """Parse a single option line"""
        # Match patterns like:
        # -v, --verbose              Enable verbose mode
        # --count <INT>              Number of items
        # --manifest-path <PATH>     Path to manifest
        
        # Extract option names
        option_pattern = r'(-[\w-]+(?:,?\s+-[\w-]+)*)'
        match = re.search(option_pattern, line)
        if not match:
            return None
        
        options_str = match.group(1)
        names = [opt.strip() for opt in re.findall(r'-[\w-]+', options_str)]
        
        # Look for argument placeholder after the option names
        # Common patterns: <ARG>, <ARG_NAME>, [ARG], {choices}
        arg_placeholder_pattern = r'(?:-[\w-]+(?:,?\s+-[\w-]+)*)\s+(<[\w-]+>|<[\w-]+>\.\.\.|\[[\w-]+\]|[\w_]+(?=\s{2,}))'
        arg_match = re.search(arg_placeholder_pattern, line)
        has_argument = arg_match is not None
        
        # Extract description (everything after option names and optional arg placeholder)
        if has_argument:
            desc_match = re.search(r'(?:-[\w-]+(?:,?\s+-[\w-]+)*)\s+(?:<[\w-]+>|<[\w-]+>\.\.\.|\[[\w-]+\]|[\w_]+)\s+(.*)', line)
        else:
            desc_match = re.search(r'(?:-[\w-]+(?:,?\s+-[\w-]+)*)\s+(.*)', line)
        description = desc_match.group(1).strip() if desc_match else ""
        
        # Detect type from argument placeholder or context
        arg_type = "flag"
        choices = []
        
        if has_argument:
            # Option takes an argument - determine type
            if 'PATH' in line.upper() or 'FILE' in line.upper() or '<PATH>' in line.upper():
                arg_type = "path"
            elif 'INT' in line.upper() or 'NUMBER' in line.upper() or '<INT>' in line.upper():
                arg_type = "int"
            else:
                arg_type = "string"
        # else: stays as "flag"
        
        # Detect required
        required = '[required]' in line.lower() or '(required)' in line.lower()
        
        return CommandOption(
            names=names,
            description=description,
            arg_type=arg_type,
            choices=choices,
            required=required
        )


class CLIGuiGenerator:
    """Generate GUI from CLI command schema"""
    
    def __init__(self, base_command: List[str], recursive: bool = True, max_depth: int = 3, cache_file: Optional[str] = None):
        self.base_command = base_command
        self.parser = HelpParser()
        self.recursive = recursive
        self.max_depth = max_depth
        self.root_schema: Optional[CommandSchema] = None
        self.subcommand_combos: List[ComboBox] = []  # Track all subcommand dropdowns
        self.positional_widgets: Dict[str, Any] = {}  # Track positional arg widgets
        self.cache_file = cache_file or self._get_default_cache_file()
    
    def _get_default_cache_file(self) -> str:
        """Get default cache file path next to this script"""
        script_dir = Path(__file__).parent
        cmd_name = '_'.join(self.base_command)
        return str(script_dir / f"{cmd_name}_cache.json")
    
    def _schema_to_dict(self, schema: CommandSchema) -> Dict:
        """Convert CommandSchema to JSON-serializable dict"""
        return {
            'name': schema.name,
            'description': schema.description,
            'positional_args': [asdict(arg) for arg in schema.positional_args],
            'options': [asdict(opt) for opt in schema.options],
            'subcommands': {name: self._schema_to_dict(subcmd) for name, subcmd in schema.subcommands.items()}
        }
    
    def _dict_to_schema(self, data: Dict) -> CommandSchema:
        """Convert dict back to CommandSchema"""
        schema = CommandSchema(
            name=data['name'],
            description=data['description'],
            positional_args=[PositionalArgument(**arg) for arg in data.get('positional_args', [])],
            options=[CommandOption(**opt) for opt in data.get('options', [])],
            subcommands={}
        )
        for name, subcmd_data in data.get('subcommands', {}).items():
            schema.subcommands[name] = self._dict_to_schema(subcmd_data)
        return schema
    
    def _save_cache(self, schema: CommandSchema):
        """Save schema to JSON cache file"""
        try:
            cache_data = {
                'version': 1,
                'max_depth': self.max_depth,
                'schema': self._schema_to_dict(schema)
            }
            with open(self.cache_file, 'w') as f:
                json.dump(cache_data, f, indent=2)
            print(f"Cache saved to {self.cache_file}")
        except Exception as e:
            print(f"Warning: Could not save cache: {e}")
    
    def _load_cache(self) -> Optional[CommandSchema]:
        """Load schema from JSON cache file"""
        try:
            if not os.path.exists(self.cache_file):
                return None
            
            with open(self.cache_file, 'r') as f:
                cache_data = json.load(f)
            
            # Check if cache is compatible
            if cache_data.get('version') != 1:
                print("Cache version mismatch, reparsing...")
                return None
            
            if cache_data.get('max_depth', 0) < self.max_depth:
                print("Cache max_depth is lower than requested, reparsing...")
                return None
            
            print(f"Loaded from cache: {self.cache_file}")
            return self._dict_to_schema(cache_data['schema'])
        except Exception as e:
            print(f"Warning: Could not load cache: {e}")
            return None
    
    def get_root_schema(self) -> Optional[CommandSchema]:
        """Get the full command tree (from cache or by parsing)"""
        if self.root_schema is None:
            # Try loading from cache first
            self.root_schema = self._load_cache()
            
            # If cache miss, parse from help
            if self.root_schema is None:
                print("Parsing help text (this may take a moment)...")
                self.root_schema = self.parser.parse_help(
                    self.base_command, 
                    recursive=self.recursive, 
                    max_depth=self.max_depth
                )
                # Save to cache for next time
                if self.root_schema:
                    self._save_cache(self.root_schema)
        
        return self.root_schema
    
    def get_schema_at_path(self, subcommand_path: List[str]) -> Optional[CommandSchema]:
        """Navigate to a specific subcommand in the tree"""
        schema = self.get_root_schema()
        if not schema:
            return None
        
        for subcmd in subcommand_path:
            if subcmd and subcmd != '(none)' and subcmd in schema.subcommands:
                schema = schema.subcommands[subcmd]
            else:
                break
        
        return schema
    
    def create_gui(self) -> QWidget:
        """Create main GUI widget"""
        widget = QWidget()
        layout = QVBoxLayout()
        
        # Get base command schema (this may take a moment for recursive parsing)
        base_schema = self.get_root_schema()
        if not base_schema:
            layout.addWidget(QLabel("Error: Could not parse command"))
            widget.setLayout(layout)
            return widget
        
        # Title
        title = QLabel(f"<h2>{base_schema.name.upper()} Command Builder</h2>")
        layout.addWidget(title)
        
        if base_schema.description:
            desc = QLabel(base_schema.description)
            desc.setWordWrap(True)
            layout.addWidget(desc)
        
        # Container for cascading subcommand selectors
        self.subcommands_container = QWidget()
        self.subcommands_layout = QVBoxLayout()
        self.subcommands_container.setLayout(self.subcommands_layout)
        layout.addWidget(self.subcommands_container)
        
        # Initialize subcommand combos
        self.subcommand_combos = []
        self._build_subcommand_selectors()
        
        # Container for options (will update dynamically)
        self.options_container = QWidget()
        self.options_layout = QVBoxLayout()
        self.options_container.setLayout(self.options_layout)
        
        scroll = QScrollArea()
        scroll.setWidget(self.options_container)
        scroll.setWidgetResizable(True)
        scroll.setMinimumHeight(300)
        layout.addWidget(scroll)
        
        # Command preview (editable)
        layout.addWidget(QLabel("<b>Command Preview (Editable):</b>"))
        self.command_preview = TextEdit()
        self.command_preview.native.setMaximumHeight(60)
        self.command_preview.native.setReadOnly(False)  # Make it editable!
        layout.addWidget(self.command_preview.native)
        
        # Execute button
        exec_button = PushButton(text="Execute Command")
        exec_button.clicked.connect(self._execute_command)
        layout.addWidget(exec_button.native)
        
        # Output display
        layout.addWidget(QLabel("<b>Output:</b>"))
        self.output_display = TextEdit()
        self.output_display.native.setMinimumHeight(200)
        self.output_display.native.setReadOnly(True)
        layout.addWidget(self.output_display.native)
        
        widget.setLayout(layout)
        widget.setMinimumWidth(700)
        widget.setMinimumHeight(800)
        
        # Initial update
        self._update_options()
        
        return widget
    
    def _build_subcommand_selectors(self):
        """Build initial set of cascading subcommand dropdowns"""
        schema = self.get_root_schema()
        if schema and schema.subcommands:
            self._add_subcommand_level(0)
    
    def _add_subcommand_level(self, level: int):
        """Add a subcommand dropdown at the specified level"""
        # Get the current path up to this level
        current_path = self._get_current_subcommand_path()[:level]
        schema = self.get_schema_at_path(current_path)
        
        if not schema or not schema.subcommands:
            return
        
        # Create label and combo
        label = QLabel(f"<b>Level {level + 1} Subcommand:</b>" if level > 0 else "<b>Select Subcommand:</b>")
        choices = ['(none)'] + sorted(schema.subcommands.keys())
        combo = ComboBox(choices=choices)
        combo.changed.connect(lambda val, lvl=level: self._on_subcommand_changed(lvl, val))
        
        self.subcommands_layout.addWidget(label)
        self.subcommands_layout.addWidget(combo.native)
        
        # Track the combo
        if level >= len(self.subcommand_combos):
            self.subcommand_combos.append(combo)
        else:
            self.subcommand_combos[level] = combo
    
    def _on_subcommand_changed(self, level: int, value: str):
        """Handle subcommand selection change at a specific level"""
        # Remove any subcommand levels after this one
        while len(self.subcommand_combos) > level + 1:
            removed_combo = self.subcommand_combos.pop()
            # Remove the combo and its label from layout
            for i in range(self.subcommands_layout.count() - 1, -1, -1):
                item = self.subcommands_layout.itemAt(i)
                if item and item.widget():
                    if item.widget() == removed_combo.native:
                        self.subcommands_layout.takeAt(i).widget().deleteLater()
                        # Also remove the label before it
                        if i > 0:
                            self.subcommands_layout.takeAt(i - 1).widget().deleteLater()
                        break
        
        # If a valid subcommand is selected, check if it has sub-subcommands
        if value and value != '(none)':
            current_path = self._get_current_subcommand_path()
            schema = self.get_schema_at_path(current_path)
            if schema and schema.subcommands:
                self._add_subcommand_level(level + 1)
        
        # Update options display
        self._update_options()
    
    def _get_current_subcommand_path(self) -> List[str]:
        """Get the current path of selected subcommands"""
        path = []
        for combo in self.subcommand_combos:
            value = combo.value
            if value and value != '(none)':
                path.append(value)
            else:
                break
        return path
    
    def _update_options(self):
        """Update options display based on selected subcommand path"""
        # Clear existing options
        while self.options_layout.count():
            item = self.options_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        
        # Get current subcommand path
        current_path = self._get_current_subcommand_path()
        
        # Get schema for current selection
        schema = self.get_schema_at_path(current_path)
        if not schema:
            msg = "No options available"
            if not current_path:
                msg += " (select a subcommand to see options)"
            self.options_layout.addWidget(QLabel(msg))
            self._update_command_preview()
            return
        
        # Show positional arguments first (if any)
        self.positional_widgets = {}
        if schema.positional_args:
            self.options_layout.addWidget(QLabel("<b style='color: #d00;'>Required Arguments:</b>"))
            for pos_arg in schema.positional_args:
                self._add_positional_widget(pos_arg)
        
        # Show options
        self.option_widgets = {}
        if schema.options:
            if schema.positional_args:  # Add spacing if we have both
                spacer = QLabel("")
                spacer.setMinimumHeight(10)
                self.options_layout.addWidget(spacer)
            self.options_layout.addWidget(QLabel("<b>Options:</b>"))
            for option in schema.options[:20]:  # Limit to avoid overwhelming UI
                self._add_option_widget(option)
        
        if not schema.positional_args and not schema.options:
            msg = "No arguments or options available"
            if not current_path:
                msg += " (select a subcommand)"
            self.options_layout.addWidget(QLabel(msg))
        
        self.options_layout.addStretch()
        self._update_command_preview()
    
    def _add_positional_widget(self, pos_arg: PositionalArgument):
        """Add widget for a single positional argument"""
        from magicgui.widgets import LineEdit
        
        container = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(5, 5, 5, 5)
        
        # Label with description
        label_text = f"<b>{pos_arg.name}</b>"
        if pos_arg.required:
            label_text += " <span style='color: #d00;'>[required]</span>"
        if pos_arg.description:
            label_text += f": {pos_arg.description}"
        label = QLabel(label_text)
        label.setWordWrap(True)
        layout.addWidget(label)
        
        # Simple text input for positional args
        widget = LineEdit()
        widget.changed.connect(self._update_command_preview)
        layout.addWidget(widget.native)
        
        container.setLayout(layout)
        self.options_layout.addWidget(container)
        
        # Store reference
        self.positional_widgets[pos_arg.name] = widget
    
    def _add_option_widget(self, option: CommandOption):
        """Add widget for a single option"""
        container = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(5, 5, 5, 5)
        
        # Label with description
        label_text = f"{', '.join(option.names)}"
        if option.required:
            label_text += " [required]"
        if option.description:
            label_text += f": {option.description}"
        label = QLabel(label_text)
        label.setWordWrap(True)
        layout.addWidget(label)
        
        # Create appropriate widget based on type
        if option.arg_type == "flag":
            from magicgui.widgets import CheckBox
            widget = CheckBox(text="Enable")
        elif option.arg_type == "int":
            from magicgui.widgets import SpinBox
            widget = SpinBox(value=0)
        elif option.arg_type == "path":
            from magicgui.widgets import FileEdit
            widget = FileEdit()
        elif option.choices:
            widget = ComboBox(choices=option.choices)
        else:
            from magicgui.widgets import LineEdit
            widget = LineEdit()
        
        widget.changed.connect(self._update_command_preview)
        layout.addWidget(widget.native)
        
        container.setLayout(layout)
        self.options_layout.addWidget(container)
        
        # Store reference
        primary_name = option.names[-1]  # Use longest form
        self.option_widgets[primary_name] = (option, widget)
    
    def _update_command_preview(self):
        """Update the command preview text"""
        cmd = self._build_command()
        self.command_preview.value = ' '.join(cmd)
    
    def _build_command(self) -> List[str]:
        """Build command from current GUI state"""
        cmd = self.base_command.copy()
        
        # Add all selected subcommands in order
        current_path = self._get_current_subcommand_path()
        cmd.extend(current_path)
        
        # Add positional arguments (after subcommands, before options)
        if hasattr(self, 'positional_widgets'):
            for pos_name, widget in self.positional_widgets.items():
                value = widget.value
                if value:  # Only add if non-empty
                    cmd.append(str(value))
        
        # Add options
        if hasattr(self, 'option_widgets'):
            for opt_name, (option, widget) in self.option_widgets.items():
                if option.arg_type == "flag":
                    if widget.value:
                        cmd.append(opt_name)
                else:
                    value = widget.value
                    if value:  # Only add if non-empty
                        cmd.extend([opt_name, str(value)])
        
        return cmd
    
    def _execute_command(self):
        """Execute the command from preview box (allowing manual edits)"""
        # Get command from preview (user may have edited it)
        cmd_str = self.command_preview.value.strip()
        if not cmd_str:
            self.output_display.value = "Error: No command to execute"
            return
        
        # Parse command string into list
        try:
            cmd = shlex.split(cmd_str)
        except Exception as e:
            self.output_display.value = f"Error parsing command: {e}"
            return
        
        self.output_display.value = f"Executing: {cmd_str}\n\n"
        
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30
            )
            output = result.stdout
            if result.stderr:
                output += f"\n--- STDERR ---\n{result.stderr}"
            if result.returncode != 0:
                output = f"[Exit code: {result.returncode}]\n{output}"
            
            self.output_display.value += output
        except Exception as e:
            self.output_display.value += f"\nError: {e}"


def main():
    """Main entry point"""
    app = typer.Typer()
    
    @app.command()
    def gui(
        max_depth: int = typer.Option(4, help="Maximum recursion depth for subcommands"),
        no_recursive: bool = typer.Option(False, help="Disable recursive parsing"),
        clear_cache: bool = typer.Option(False, help="Clear cached parsing data and reparse")
    ):
        """Create an automatic GUI for ros2 command with recursive subcommand discovery"""
        generator = CLIGuiGenerator(
            ['ros2'], 
            recursive=not no_recursive, 
            max_depth=max_depth
        )
        
        # Clear cache if requested
        if clear_cache and os.path.exists(generator.cache_file):
            os.remove(generator.cache_file)
            print(f"Cleared cache: {generator.cache_file}")
        
        qt_app = QApplication.instance() or QApplication(sys.argv)
        widget = generator.create_gui()
        widget.setWindowTitle("ROS2 Command Builder (Recursive)")
        widget.show()
        
        sys.exit(qt_app.exec_())
    
    app()


if __name__ == "__main__":
    main()

