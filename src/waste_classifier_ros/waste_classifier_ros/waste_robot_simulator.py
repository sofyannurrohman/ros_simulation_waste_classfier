#!/usr/bin/env python3
# ~/ros2_waste_classifier/src/waste_classifier_ros/waste_classifier_ros/waste_robot_simulator.py


import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import requests
import base64
import os
import time
import re
class WasteRobotSimulator(Node):
    def __init__(self):
        super().__init__('waste_robot_simulator')
        
        # ASP.NET API endpoint
        self.asp_net_url = "http://localhost:5031/api/robot/process-image"
        
        # Publishers for robot actions and status
        self.action_publisher = self.create_publisher(String, 'robot_actions', 10)
        self.status_publisher = self.create_publisher(String, 'robot_status', 10)
        self.log_publisher = self.create_publisher(String, 'simulation_log', 10)
        current_dir = os.path.dirname(os.path.abspath(__file__))
        # Get package path for test images
        self.test_images_path = os.path.join(current_dir, "test_images")
        
        # Action sequence execution
        self.current_sequence = []
        self.sequence_index = 0
        
        self.get_logger().info("🤖 Waste Robot Simulator (ROS 2) initialized")
        self.get_logger().info(f"📁 Test images path: {self.test_images_path}")
        
        # Create a timer to start the simulation after node initialization
        self.timer = self.create_timer(2.0, self.start_simulation)
        self.simulation_started = False
    def ensure_test_images(self):
        """Create placeholder test images if they don't exist"""
        test_images = [
            "plastic_bottle.png",
            "soda_can.png", 
            "cardboard_boxes.png"
        ]
        
        for image_name in test_images:
            image_path = os.path.join(self.test_images_path, image_name)
            if not os.path.exists(image_path):
                self.get_logger().warning(f"Creating placeholder image: {image_name}")
                self.create_placeholder_image(image_path)
    def extract_rag_command(self, response):
        """Extract and clean RAG command from response, handling various formats"""
        # Check for different possible field names (case-insensitive)
        rag_command = None

        # Try different field names
        for field in ['rosCommand', 'ros_command', 'ragCommand', 'rag_command', 'command']:
            if field in response and response[field] is not None:
                rag_command = response[field]
                self.publish_log(f"🔍 [DEBUG] Found command in field '{field}': {rag_command}")
                break
            
        if not rag_command:
            self.publish_log("🔍 [DEBUG] No RAG command found in response")
            return None

        # Remove markdown code blocks if present
        if isinstance(rag_command, str):
            # Handle ```bash\ncommand\n``` format
            if rag_command.startswith('```') and rag_command.endswith('```'):
                rag_command = rag_command.split('\n', 1)[1]  # Remove first line
                rag_command = rag_command.rsplit('\n', 1)[0]  # Remove last line
            elif rag_command.startswith('```'):
                rag_command = rag_command.replace('```bash', '').replace('```', '').strip()

            # Remove 'ros_command:' prefix if present
            if rag_command.startswith('ros_command:'):
                rag_command = rag_command.replace('ros_command:', '').strip()

            # Remove quotes if present
            rag_command = rag_command.strip('"\'')

            # Check if it's a valid command (not empty or None)
            if rag_command and rag_command != 'None':
                return rag_command

        self.publish_log(f"🔍 [DEBUG] Invalid or empty RAG command: {rag_command}")
        return None

    def create_placeholder_image(self, image_path):
        """Create a simple placeholder image"""
        try:
            # Create a simple text file as placeholder
            with open(image_path, 'w') as f:
                f.write(f"Placeholder image: {os.path.basename(image_path)}")
            self.get_logger().info(f"Created placeholder: {image_path}")
        except Exception as e:
            self.get_logger().error(f"Failed to create placeholder: {e}")

    def publish_log(self, message):
        """Publish log message to topic"""
        msg = String()
        msg.data = message
        self.log_publisher.publish(msg)
        self.get_logger().info(message)
    
    def simulate_image_capture(self, image_filename):
        """Simulate robot capturing an image with a camera"""
        image_path = os.path.join(self.test_images_path, image_filename)
        
        if not os.path.exists(image_path):
            self.publish_log(f"⚠️ Image file not found: {image_path}")
            return None
            
        self.publish_log(f"📷 [CAMERA] Capturing image: {image_filename}")
        
        # Simulate camera processing time
        time.sleep(1)
        
        # Read and encode image
        try:
            with open(image_path, "rb") as image_file:
                image_base64 = base64.b64encode(image_file.read()).decode('utf-8')
            
            self.publish_log(f"✅ [CAMERA] Image captured and encoded: {len(image_base64)} bytes")
            return image_base64
            
        except Exception as e:
            self.publish_log(f"❌ [CAMERA] Error capturing image: {e}")
            return None
    
    def send_to_asp_net(self, image_base64, image_name, description):
        """Send image to ASP.NET API for classification and action planning"""
        try:
            payload = {
                "imageBase64": image_base64,
                "imageName": image_name,
                "description": description,
                "robotId": "waste_robot_001"
            }

            response = requests.post(self.asp_net_url, json=payload, timeout=30)
            response.raise_for_status()

            result = response.json()
            
            # DEBUG: Print the full response
            self.publish_log(f"📨 [DEBUG] Full response: {result}")

            # Handle both old and new response formats
            if 'actionSequence' in result:
                # New: Multi-step sequence
                action_sequence = result['actionSequence']
                self.publish_log(f"📋 [PLANNER] Received {len(action_sequence)}-step action plan: {action_sequence}")
                return {
                    'classification': result.get('classification'),
                    'confidence': result.get('confidence'),
                    'action_sequence': action_sequence,
                    'rosCommand': result.get('rosCommand'),  # Add this line
                    'ragCommand': result.get('ragCommand')   # Add this line for backward compatibility
                }
            elif 'command' in result:
                # Old: Single action (backward compatibility)
                command = result['command']
                self.publish_log(f"📋 [PLANNER] Received single command: {command}")
                return {
                    'classification': result.get('classification'),
                    'confidence': result.get('confidence'),
                    'action_sequence': [command],
                    'rosCommand': result.get('rosCommand'),  # Add this line
                    'ragCommand': result.get('ragCommand')   # Add this line
                }
            else:
                self.publish_log("⚠️ [NETWORK] Unexpected response format")
                return None
            
        except Exception as e:
            self.publish_log(f"❌ [NETWORK] Error: {e}")
            return None
    def parse_rag_commands(self, rag_command):
        """Parse RAG-generated ROS commands from the response"""
        commands = []

        if not rag_command:
            return commands

        # Remove markdown code blocks and clean up
        clean_command = rag_command.strip()
        if clean_command.startswith('```') and clean_command.endswith('```'):
            clean_command = clean_command[3:-3].strip()
            if clean_command.startswith('bash'):
                clean_command = clean_command[4:].strip()

        self.publish_log(f"🔍 [DEBUG] Cleaned command: {clean_command}")

        # Split into lines and process each command
        lines = clean_command.split('\n')
        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Handle rosservice call format
            if line.startswith('rosservice call'):
                service_call = line.replace('rosservice call', '').strip()
                commands.append(service_call)
                self.publish_log(f"🔍 [DEBUG] Parsed service call: {service_call}")
            # Handle direct service call format
            elif line.startswith('/'):
                commands.append(line)
                self.publish_log(f"🔍 [DEBUG] Parsed service call: {line}")

        return commands

    def execute_rag_commands(self, rag_commands):
        """Execute the parsed RAG commands with detailed simulation"""
        if not rag_commands:
            return

        self.publish_log("🤖 [RAG] Executing RAG-generated ROS commands:")

        for i, command in enumerate(rag_commands):
            self.publish_log(f"   [{i+1}/{len(rag_commands)}] {command}")
            self.execute_single_rag_command(command)
            time.sleep(0.5)

    def execute_single_rag_command(self, command):
        """Execute a single RAG-generated command with detailed simulation"""
        try:
            self.publish_log(f"   🤖 [RAG] Executing: {command}")

            # Parse different types of RAG commands
            if 'set_gripper_force' in command or 'set_force' in command:
                # set_gripper_force(50) or gripper.set_force(55)
                force_match = re.search(r'[\(=](\d+)\)?', command)
                if force_match:
                    force = int(force_match.group(1))
                    self.publish_log(f"   🤏 [GRIPPER] Setting force to {force}N")
                    time.sleep(0.5)

            elif 'approach_item' in command:
                # approach_item('unknown', angle=0, method='careful')
                self.publish_log("   📐 [ARM] Approaching item carefully")
                time.sleep(1.0)

            elif 'grip_item' in command or 'grip(' in command:
                # grip_item('unknown') or gripper.grip()
                self.publish_log("   🤏 [GRIPPER] Gripping item")
                time.sleep(0.5)

            elif 'lift_item' in command or 'lift(' in command:
                # lift_item(10) or arm.lift(vertical_distance=10)
                height_match = re.search(r'[\(=](\d+)\)?', command)
                if height_match:
                    height = int(height_match.group(1))
                    self.publish_log(f"   📏 [ARM] Lifting item {height}cm")
                    time.sleep(0.8)

            elif 'move_to(' in command:
                # move_to('quarantine_bin', velocity=0.1)
                if 'quarantine' in command or 'unknown' in command:
                    self.publish_log("   🚨 [ARM] Moving to quarantine bin")
                    time.sleep(1.0)
                else:
                    dest_match = re.search(r"move_to\(['\"]([^'\"]+)['\"]", command)
                    if dest_match:
                        destination = dest_match.group(1)
                        self.publish_log(f"   ➡️ [ARM] Moving to {destination}")
                        time.sleep(1.0)

            elif 'move_horizontal' in command:
                # move_horizontal(velocity=0.1)
                velocity_match = re.search(r'velocity=([\d.]+)', command)
                if velocity_match:
                    velocity = float(velocity_match.group(1))
                    self.publish_log(f"   ➡️ [ARM] Moving horizontally at velocity {velocity}m/s")
                    time.sleep(0.7)

            elif '/gripper/' in command:
                # Other gripper commands
                if 'open' in command or 'release' in command:
                    self.publish_log("   ✋ [GRIPPER] Opening gripper")
                    time.sleep(0.5)
                elif 'close' in command or 'grip' in command:
                    self.publish_log("   🤏 [GRIPPER] Closing gripper")
                    time.sleep(0.5)

            else:
                self.publish_log(f"   ⚡ [COMMAND] {command}")
                time.sleep(0.5)

        except Exception as e:
            self.publish_log(f"   ❌ [RAG ERROR] Failed to execute command: {e}")

    def execute_robot_sequence(self, action_sequence, rag_command=None):
        """Execute a sequence of actions from LLM, with RAG command support"""
        # DEBUG: Log what we received
        self.publish_log(f"🔍 [DEBUG] RAG command received: {rag_command}")
        self.publish_log(f"🔍 [DEBUG] Action sequence: {action_sequence}")

        # First, try to use RAG commands if available
        if rag_command and self.has_rag_commands(rag_command):
            self.publish_log("🎯 [RAG] RAG commands detected, attempting to parse...")
            rag_commands = self.parse_rag_commands(rag_command)
            self.publish_log(f"🔍 [DEBUG] Parsed RAG commands: {rag_commands}")

            if rag_commands:
                self.publish_log("🎯 [RAG] Using AI-generated detailed commands")
                self.execute_rag_commands(rag_commands)
                return
            else:
                self.publish_log("⚠️ [RAG] No commands parsed from RAG response")
        else:
            self.publish_log("ℹ️ [RAG] No RAG commands found or not detected")

        # Fallback to generic sequence
        self.publish_log("🔄 [FALLBACK] Using generic action sequence")
        if isinstance(action_sequence, str):
            self.execute_robot_command(action_sequence, "unknown", 0.0)
        else:
            self.publish_log(f"📋 [PLANNER] Executing sequence of {len(action_sequence)} actions")

            for i, action in enumerate(action_sequence):
                self.publish_log(f"🔹 [STEP {i + 1}/{len(action_sequence)}] {action}")
                self.execute_single_action(action)

            self.publish_log("✅ [PLANNER] Action sequence completed!")

    def execute_sequence_step(self):
        """Execute next step in the action sequence"""
        if self.sequence_index < len(self.current_sequence):
            action = self.current_sequence[self.sequence_index]
            self.publish_log(f"🔹 [STEP {self.sequence_index + 1}/{len(self.current_sequence)}] {action}")
            self.execute_single_action(action)
            self.sequence_index += 1
        else:
            # Sequence completed
            self.sequence_timer.cancel()
            self.publish_log("✅ [PLANNER] Action sequence completed!")

    def execute_single_action(self, action):
        """Execute a single action from sequence"""
        action_lower = action.lower()
        
        if "move_to" in action_lower:
            self.simulate_movement(action)
        elif "grasp" in action_lower or "pick" in action_lower:
            self.simulate_grasping()
        elif "release" in action_lower or "drop" in action_lower:
            self.simulate_releasing()
        elif "scan" in action_lower or "inspect" in action_lower:
            self.simulate_scanning()
        elif "clean" in action_lower or "decontaminate" in action_lower:
            self.simulate_cleaning()
        elif "emergency" in action_lower or "stop" in action_lower:
            self.simulate_emergency_stop()
        elif "request" in action_lower or "help" in action_lower:
            self.simulate_human_request()
        elif "home" in action_lower:
            self.simulate_return_home()
        else:
            self.publish_log(f"⚡ [ACTION] {action}")
            time.sleep(1)

    # --- NEW ACTION METHODS ---
    def simulate_movement(self, destination):
        """Simulate moving to a specific location"""
        if "plastic" in destination:
            self.simulate_plastic_disposal()
        elif "metal" in destination:
            self.simulate_metal_disposal()
        elif "glass" in destination:
            self.simulate_glass_disposal()
        elif "paper" in destination or "cardboard" in destination:
            self.simulate_paper_disposal()
        elif "unknown" in destination:
            self.simulate_unknown_disposal()
        elif "home" in destination:
            self.simulate_return_home()
        else:
            self.publish_log(f"➡️ [MOVEMENT] Moving to {destination}")
            time.sleep(1)
            self.publish_log(f"🎯 [MOVEMENT] Arrived at {destination}")

    def simulate_grasping(self):
        """Simulate grasping an object"""
        self.publish_log("🤖 [GRASP] Activating gripper...")
        time.sleep(0.5)
        self.publish_log("✅ [GRASP] Object secured")
        time.sleep(0.3)

    def simulate_releasing(self):
        """Simulate releasing an object"""
        self.publish_log("🤖 [RELEASE] Opening gripper...")
        time.sleep(0.5)
        self.publish_log("✅ [RELEASE] Object released")
        time.sleep(0.3)

    def simulate_scanning(self):
        """Simulate scanning an object"""
        self.publish_log("🔍 [SCAN] Scanning object...")
        time.sleep(1)
        self.publish_log("✅ [SCAN] Scan completed")

    def simulate_cleaning(self):
        """Simulate cleaning procedure"""
        self.publish_log("🧹 [CLEAN] Starting cleaning procedure...")
        time.sleep(1)
        self.publish_log("✅ [CLEAN] Cleaning completed")

    def simulate_emergency_stop(self):
        """Simulate emergency stop"""
        self.publish_log("🛑 [EMERGENCY] Emergency stop activated!")
        time.sleep(1)
        self.publish_log("⚠️ [EMERGENCY] System halted, awaiting instructions")

    def simulate_human_request(self):
        """Simulate requesting human assistance"""
        self.publish_log("👨‍💼 [ASSISTANCE] Requesting human assistance...")
        time.sleep(1)
        self.publish_log("✅ [ASSISTANCE] Request sent")

    def simulate_return_home(self):
        """Simulate returning to home position"""
        self.publish_log("🏠 [HOME] Returning to home position...")
        time.sleep(1)
        self.publish_log("✅ [HOME] Home position reached")

    def execute_robot_command(self, command, classification, confidence):
        """Simulate robot executing movement commands"""
        # Validate inputs to prevent None values
        if command is None:
            command = "move_to_unknown_bin"
        if classification is None:
            classification = "unknown"
        if confidence is None:
            confidence = 0.0

        self.publish_log(f"⚡ [ACTUATOR] Executing command: {command}")

        # Publish the command to ROS topic (with validation)
        action_msg = String()
        action_msg.data = str(command)  # Ensure it's a string
        self.action_publisher.publish(action_msg)

        status_msg = String()
        status_msg.data = f"Executing: {command}"
        self.status_publisher.publish(status_msg)

        # Simulate different robot actions based on waste type
        command_str = str(command).lower()  # Convert to string and lowercase
        if "plastic" in command_str:
            self.simulate_plastic_disposal()
        elif "metal" in command_str:
            self.simulate_metal_disposal()
        elif "glass" in command_str:
            self.simulate_glass_disposal()
        elif "paper" in command_str or "cardboard" in command_str:
            self.simulate_paper_disposal()
        else:
            self.simulate_unknown_disposal()
    
    def simulate_plastic_disposal(self):
        """Simulate plastic waste disposal sequence"""
        self.publish_log("🔄 [ACTION] Starting plastic disposal sequence...")
        time.sleep(0.5)
        self.publish_log("➡️ [ACTION] Moving to plastic bin area...")
        time.sleep(1)
        self.publish_log("🎯 [ACTION] Aligning with plastic bin...")
        time.sleep(0.5)
        self.publish_log("✋ [ACTION] Opening gripper...")
        time.sleep(0.3)
        self.publish_log("🗑️ [ACTION] Releasing item into plastic bin...")
        time.sleep(0.5)
        self.publish_log("🤏 [ACTION] Closing gripper...")
        time.sleep(0.3)
        self.publish_log("🏠 [ACTION] Returning to home position...")
        time.sleep(1)
        self.publish_log("✅ [ACTION] Plastic disposal completed! ✓")
    
    def simulate_metal_disposal(self):
        """Simulate metal waste disposal sequence"""
        self.publish_log("🔄 [ACTION] Starting metal disposal sequence...")
        time.sleep(0.5)
        self.publish_log("➡️ [ACTION] Moving to metal bin area...")
        time.sleep(1)
        self.publish_log("🎯 [ACTION] Aligning with metal bin...")
        time.sleep(0.5)
        self.publish_log("🧲 [ACTION] Activating magnetic gripper...")
        time.sleep(0.3)
        self.publish_log("🗑️ [ACTION] Releasing metal item...")
        time.sleep(0.5)
        self.publish_log("🔌 [ACTION] Deactivating magnet...")
        time.sleep(0.3)
        self.publish_log("🏠 [ACTION] Returning to home position...")
        time.sleep(1)
        self.publish_log("✅ [ACTION] Metal disposal completed! ✓")
    
    def simulate_glass_disposal(self):
        """Simulate glass waste disposal sequence"""
        self.publish_log("🔄 [ACTION] Starting glass disposal sequence...")
        time.sleep(0.5)
        self.publish_log("🐌 [ACTION] Moving slowly to glass bin...")
        time.sleep(1.5)
        self.publish_log("🎯 [ACTION] Carefully aligning with glass bin...")
        time.sleep(0.5)
        self.publish_log("👐 [ACTION] Gently releasing glass item...")
        time.sleep(0.5)
        self.publish_log("🏠 [ACTION] Returning to home position...")
        time.sleep(1)
        self.publish_log("✅ [ACTION] Glass disposal completed! ✓")
    
    def simulate_paper_disposal(self):
        """Simulate paper/cardboard disposal sequence"""
        self.publish_log("🔄 [ACTION] Starting paper disposal sequence...")
        time.sleep(0.5)
        self.publish_log("➡️ [ACTION] Moving to paper bin area...")
        time.sleep(1)
        self.publish_log("🎯 [ACTION] Aligning with paper bin...")
        time.sleep(0.5)
        self.publish_log("🗑️ [ACTION] Releasing paper item...")
        time.sleep(0.3)
        self.publish_log("🏠 [ACTION] Returning to home position...")
        time.sleep(1)
        self.publish_log("✅ [ACTION] Paper disposal completed! ✓")
    
    def simulate_unknown_disposal(self):
        """Simulate unknown waste disposal sequence"""
        self.publish_log("🔄 [ACTION] Starting unknown waste disposal...")
        time.sleep(0.5)
        self.publish_log("➡️ [ACTION] Moving to general waste bin...")
        time.sleep(1)
        self.publish_log("🗑️ [ACTION] Releasing item...")
        time.sleep(0.5)
        self.publish_log("🏠 [ACTION] Returning to home position...")
        time.sleep(1)
        self.publish_log("✅ [ACTION] Unknown waste disposal completed! ✓")
    def has_rag_commands(self, rag_command):
        """Check if the command contains RAG-generated ROS commands"""
        if not rag_command or rag_command == 'None':
            return False

        # Check if it's a complete command sequence
        rag_indicators = [
            'rosservice call',
            'set_force',
            'move_to_position',
            'lift',
            'move_horizontal'
        ]

        # Count how many indicators we find
        indicator_count = sum(1 for indicator in rag_indicators if indicator in rag_command)

        # Consider it a RAG command if we find at least 2 indicators
        has_rag = indicator_count >= 2

        self.publish_log(f"🔍 [DEBUG] RAG detection: {has_rag} ({indicator_count} indicators)")
        return has_rag


    def start_simulation(self):
        """Start the main simulation"""
        if self.simulation_started:
            return
            
        self.simulation_started = True
        self.timer.cancel()  # Stop the timer
        
        self.publish_log("🚀 === Waste Robot Simulation Started ===")
        
        # Test images with descriptions
        test_scenarios = [
            ("plastic_bottle.png", "A clear plastic water bottle"),
            ("soda_can.png", "Aluminum soda can"),
            ("cardboard_boxes.png", "Cardboard packaging box"),
        ]
        
        for image_name, description in test_scenarios:
            if not rclpy.ok():
                break
                
            self.publish_log(f"\n📦 === Processing: {image_name} ===")
            
            # Simulate image capture
            image_base64 = self.simulate_image_capture(image_name)
            
            if not image_base64:
                self.publish_log(f"⏭️ Skipping {image_name} - image capture failed")
                continue
            
            # Send to ASP.NET for classification
            result = self.send_to_asp_net(image_base64, image_name, description)
            
            if result:
                # Extract and clean RAG command using the parsing function
                rag_command = self.extract_rag_command(result)

                # DEBUG: Log what we got
                self.publish_log(f"📨 [NETWORK] Received RAG command: {rag_command}")
                self.publish_log(f"🔍 [DEBUG] Raw rosCommand: {result.get('rosCommand')}")
                self.publish_log(f"🔍 [DEBUG] Extracted RAG command: {rag_command}")

                # Handle both sequence and single command responses
                if 'action_sequence' in result:
                    self.execute_robot_sequence(result['action_sequence'], rag_command)
                else:
                    # Old format fallback
                    self.execute_robot_command(
                        result.get('command', 'move_to_unknown_bin'),
                        result.get('classification', 'unknown'),
                        result.get('confidence', 0.0)
                    )
            else:
                self.publish_log("❌ Classification failed, executing emergency disposal")
                self.execute_robot_command(
                    "move_to_unknown_bin",
                    "unknown",
                    0.0
                )
            
            # Wait between items
            time.sleep(3)
        
        self.publish_log("🤖 === Simulation is Completed Now Ambatublow === 🤖")
        self.publish_log("💡 Press Ctrl+C to exit")
def main(args=None):
    rclpy.init(args=args)
    robot_simulator = None
    
    try:
        robot_simulator = WasteRobotSimulator()
        
        # Keep the node running
        rclpy.spin(robot_simulator)
        
    except KeyboardInterrupt:
        print("\nSimulation interrupted by user")
    except Exception as e:
        print(f"Simulation error: {e}")
    finally:
        if robot_simulator is not None:
            robot_simulator.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()